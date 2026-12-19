# CivicFlow AI Agents & Workflow

This document describes the five specialized AI agents, shared workflow state, deterministic scoring, security guardrails, sequential LangGraph orchestration, LLM provider configuration, and agent evaluation harness implemented in Phase 8.

> **Status note:** on 2026-12-17 all five agents ran live on `openai/gpt-oss-120b` (Groq) with a fictional complaint, from submission to an assigned work order with a policy citation. Accuracy has **not** been measured: the evaluation set has not been run on the live model (P8-T12). Conditional review routing and checkpoints are described in `docs/langgraph.md`.

---

## 1. Five Specialized Agents

Each agent lives in its own package under `backend/app/agents/<name>/` with `__init__.py`, `schema.py`, `prompt.py`, `tools.py`, and `agent.py`. Every runner shares the uniform signature:

```python
run_<name>_agent(
    state: WorkflowState,
    *,
    session: Session,
    settings: Settings,
    llm_client: LLMClientAPI,
    activity: AgentActivity | None = None,  # collects the steps described in Section 5
) -> dict[str, Any]
```

(`run_prioritization_agent` also accepts an optional `sensitive_place_lookup` hook.)

| Agent | Prompt Version | Purpose | LLM Work | Deterministic Python & Validation | State Output Section |
|---|---|---|---|---|---|
| **Complaint** (`backend/app/agents/complaint/`) | `complaint-v2` | Classify and extract structured facts from intake text and processed evidence. | Summarize complaint, pick active category, extract `details`, `hazard_indicators`, `possible_multiple_issues`, textual `location_clues`, and `confidence`. | Loads active `Category` rows (`list_active_categories`), validates `category_id` / `category_name` against active categories, and rejects coordinate keys (`ComplaintAgentOutput`). | `state["complaint"]` |
| **Verification** (`backend/app/agents/verification/`) | `verification-v2` | Check completeness, contradictions, jurisdiction, and nearby open duplicates. | Assess `is_complete`, `missing_details`, `contradictions`, `possible_duplicate_ids`, `citizen_question`, and `confidence`. | Runs `gather_gis_context` (`lookup_jurisdiction` + `search_nearby_complaints` using `DuplicatesConfig`, defaulting to `50.0 m` / `14 days`), ensures `possible_duplicate_ids` is a subset of `nearby_open` IDs and `citizen_question` is non-empty when `is_complete=False` (`VerificationStateOutput`). | `state["verification"]` |
| **Prioritization** (`backend/app/agents/prioritization/`) | `prioritization-v3` | Rate qualitative urgency/impact factors without computing scores. | Rate qualitative factors (`"none"`, `"low"`, `"medium"`, `"high"`, or `null`) with justifications and `confidence` (`PrioritizationLLMOutput`). | Strips any measurable factors (`report_count`, `sensitive_place_nearby`), computes measurable factors (`gather_measurable_factors`), merges staff edits via `effective_factor_ratings`, computes score/level via `services/scoring.py`, and persists `PriorityAssessment`. | `state["prioritization"]` |
| **Department** (`backend/app/agents/department/`) | `department-v3` | Route the complaint to a valid active municipal department. | Select from supplied candidate departments (or explain the single pre-selected candidate) using retrieved policy passages (`DepartmentAgentOutput`). | Resolves candidates via `find_candidate_departments` (walking `area_id` up its `parent_id` chain to `area_id IS NULL`), forces single-candidate selection, validates `department_id` in candidate IDs and `cited_chunk_ids` in retrieved chunks. If 0 candidates exist, skips the LLM and records `no_department_match` in `control["review_reasons"]`. | `state["department"]` |
| **Resolution** (`backend/app/agents/resolution/`) | `resolution-v3` | Draft an actionable work order grounded in retrieved municipal policy passages. | Draft `title`, `summary`, `recommended_actions`, `cited_chunk_ids`, and `confidence` (`ResolutionAgentOutput`). | Resolves effective category, priority, department, and location; retrieves SOP passages (`retrieve_sop_passages`); enforces `cited_chunk_ids` subset of retrieved chunks; enforces `is_ai_suggested=True` / `label="AI-suggested"` (`BR-07`); builds `work_order_draft` without changing status or creating a `WorkOrder` row. | `state["resolution"]` |

---

**Shared rules (2026-12-17).** Every provider runs at temperature 0. Agent "tools" are Python functions that run before the model call; the model never calls a tool itself. Only the Department and Resolution Agents search the policy knowledge base (BM25 and BGE-M3 vector search, fused with RRF). When neither cites a passage, Python adds that no supporting policy was found, or that the search was unavailable (EC-16). The prompts forbid stating unreported facts such as depth or size; this is a prompt rule, so staff review remains the check.

## 2. Service Access Matrix

Per `SYSTEM_ARCHITECTURE.md` Section 8.3, each agent has access only to the supporting services required for its role:

| Agent | RAG | GIS | File Evidence | LLM |
|---|---|---|---|---|
| **Complaint** | No | No | Processed findings (`inputs["parts"]`) | Yes |
| **Verification** | No | Yes (`lookup_jurisdiction`, `search_nearby_complaints`) | Processed findings (`inputs["parts"]`) | Yes |
| **Prioritization** | No | Yes (sensitive-place lookup hook) | Processed findings (`inputs["parts"]`) | Yes |
| **Department** | Yes (`retrieve_routing_policies`) | Yes (area hierarchy / jurisdiction summary) | No | Yes |
| **Resolution** | Yes (`retrieve_sop_passages`) | No | File ID references only (`inputs["file_ids"]`) | Yes |

Agents never invoke HITL directly, never mutate complaint status (reserved for `backend/app/services/lifecycle.py`), and never create `WorkOrder` database rows.

---

## 3. `WorkflowState` Ownership & Staff-Precedence Resolution

Defined in `backend/app/workflow/state.py` (`P8-T01`, `P8-T02`), `WorkflowState` is a JSON-serializable `TypedDict` passed between LangGraph nodes and checkpoints. Raw file bytes and database sessions are never stored in state.

### Section Ownership

- `identity` (load step): `complaint_id`, `reference`, `workflow_run_id`, `graph_version`, `thread_id`.
- `inputs` (load step / citizen reply): `description`, `suggested_category_id`, `parts` (normalized multimodal extractions), `file_ids`.
- `location` (load step / staff decision): `latitude`, `longitude`, `location_source`, `location_accuracy_m`, `address_text`, `area_id`.
- `complaint`: Complaint Agent output (`None` on failure).
- `verification`: Verification Agent + GIS output (`None` on failure).
- `prioritization`: Prioritization Agent + deterministic scoring output (`None` on failure).
- `department`: Department Agent output (`None` on failure).
- `resolution`: Resolution Agent `work_order_draft` and citations (`None` on failure).
- `decisions`: Chronological list of staff review decisions and `edits` appended by review steps.
- `control`: `current_step`, `review_reasons`, `retry_counts`, `info_request_count`, `errors`, `pilot_review_all`, `should_stop`, `terminal_decision`, `work_order_id`, `restart_from`.

Use `make_initial_state(...)` to construct a clean initial `WorkflowState`.

### Staff-Precedence `effective_value` Resolution

Staff edits stored in `state["decisions"]` **never overwrite** agent sections; both values remain preserved for audit and override statistics (`FR-21`, `BR-06`). Downstream steps read effective values through:

- `effective_category_id(state)` — latest staff `category_id` edit over `state["complaint"]["category_id"]`.
- `effective_location(state)` — merges chronological staff location edits over `state["location"]`.
- `effective_factor_ratings(state)` — merges staff factor edits over `state["prioritization"]["factor_ratings"]`.
- `effective_priority_level(state)` — latest staff `priority_level` override over `state["prioritization"]["level"]`.
- `effective_department_id(state)` — latest staff `department_id` edit over `state["department"]["department_id"]`.
- `effective_work_order_draft(state)` — merges staff draft field edits (`title`, `summary`, `recommended_actions`, `citations`, `notes`, `target_date`) over `state["resolution"]["work_order_draft"]`.
- `effective_value(state, key, default=None)` — dispatches to the specialized resolvers above or searches `state["decisions"]` (latest first) followed by state sections.

---

## 4. Deterministic Python Scoring (`BR-10`–`BR-12`)

Implemented in `backend/app/services/scoring.py` (`P8-T07`), `calculate_priority(config, config_version_id, factor_inputs)` computes reproducible scores and levels strictly in Python:

$$\text{score} = \text{round\_half\_up}\!\left(100 \times \frac{\sum_{f \in \text{present}} w_f \cdot v_f}{\sum_{f \in \text{present}} w_f},\; 2\right)$$

- **Precision & bounds:** Computed with `decimal.Decimal` and `ROUND_HALF_UP`, clamped to `[0.00, 100.00]`.
- **Rating resolution:** Each `FactorRatingInput` resolves either a direct `numeric_value` in `[0.0, 1.0]` or maps `rating` via `config.rating_scale`.
- **Missing factor rule (`BR-12`):** Every configured factor with `weight > 0` whose value cannot be resolved is appended to `ScoringResult.missing_factors`, recorded with `missing=True` and `value=None`, and excluded from `present_weight_sum` — missing factors are **never** silently treated as zero.
- **Level boundaries:** `_level_for_score` maps `< boundaries.medium` $\to$ `"low"`, `< boundaries.high` $\to$ `"medium"`, `< boundaries.critical` $\to$ `"high"`, and `>= boundaries.critical` $\to$ `"critical"`.
- **Factors and their source:** the model rates `severity`, `safety_risk`, `location_sensitivity`, `people_affected`, `duration` and `environmental_conditions` in one call. Python measures `report_count` (confirmed duplicates) and `recurrence` (PostGIS: resolved or closed complaints of the same category within `recurrence_distance_m`, default 50 m, in `recurrence_window_days`, default 180; 0, 1, 2, 3+ map to none, low, medium, high).
- **Optional factor:** only `environmental_conditions` is left out of the average without a review.
- **Unknown factors:** an unrated `location_sensitivity`, `people_affected` or `duration` raises `missing_factor`. The score is saved as provisional. Staff either fill the value in, or choose site inspection; the officer then records it with `POST /work-orders/{id}/inspection`, which recalculates the priority with the same configuration version (a staff override stays in force).
- **Nearby places:** `app/support/gis/places.py` asks an OpenStreetMap Overpass server (`PLACES_LOOKUP_URL`) for places within 250 m. A school, college, university, kindergarten, hospital or clinic within 100 m rates `high`; one within 250 m, or a bus stop, bus station or market within 100 m, rates `medium`. It can only raise the model's rating. If the lookup fails, only the text is used. The free public server is often slow (32 to 47 seconds when it answered in testing) or busy, and OpenStreetMap may not list every place.
- **Sensitive places data:** none is loaded. `sensitive_place_nearby` still works if a configuration gives it a weight, but is then marked `unavailable`.
- **Labels:** the web app shows `critical`, `high`, `medium`, `low` as P0, P1, P2, P3.
- **Nothing rated:** if no factor has a value, the workflow state holds no score or level.
- **Report count bands [Proposed, `PC-05`]:** 0 linked reports is none, 1-2 low, 3-5 medium, 6 or more high.
- **Sample configuration (`PC-05`, `BR-16`):** `backend/app/services/sample_data.py` seeds `[SAMPLE]` scoring weights (`severity: 3`, `safety_risk: 3`, `location_sensitivity: 2`, `people_affected: 2`, `duration: 1`, `recurrence: 1`, `report_count: 1`, `environmental_conditions: 1`), scale (`none: 0`, `low: 0.33`, `medium: 0.66`, `high: 1`), and boundaries (`medium: 25`, `high: 50`, `critical: 75`) marked `is_sample=True`.

---

## 5. Security Guardrails, Retries & `AgentRun` Logging

Shared helpers live in `backend/app/agents/base.py` (`P8-T03`):

- **PII masking (`mask_pii`):** Replaces email addresses and phone numbers in text sent to the model. Dates are kept, as are short space-separated numbers such as `2500 3000 litres`. Names typed inside a description are not detected.
- **Untrusted-data fencing (`fence_untrusted`):** Optionally applies `mask_pii`, escapes any embedded `<untrusted_data` / `</untrusted_data` tags to `&lt;UNTRUSTED_DATA` / `&lt;/UNTRUSTED_DATA`, bounds text to `max_chars` (appending `... [truncated]`), and wraps the payload in `<UNTRUSTED_DATA label="...">...</UNTRUSTED_DATA>` preceded by an explicit instruction-isolation banner (`AI-29`).
- **Coordinate & citation blocking:** Any agent answer containing a latitude/longitude pair in its text is rejected. Extra coordinate fields are rejected or dropped by the schemas. Unretrieved `cited_chunk_ids` and unverified `possible_duplicate_ids` are rejected.
- **Retry & audit logging (`run_agent_with_retry`):**
  - Runs up to `1 + max_retries` attempts (`LLM_MAX_RETRIES`, default `2`).
  - Retries `LLMBadOutputError`, `ValidationError`, `ValueError`, and retryable `LLMError` (`LLMUnavailableError`). After a rejected answer, the next request includes the reason, fenced as data.
  - The Prioritization Agent must return every requested factor (a `null` rating is allowed).
  - Stops immediately on non-retryable `LLMError` (such as `LLMAuthError`).
  - Stops immediately when the provider's **daily** limit is used up (`LLMQuotaExhaustedError`, a kind of `LLMUnavailableError`; a 429 that names "requests per day" or "tokens per day"). Retrying cannot help until the limit renews, and each retry would spend more of the allowance. The complaint goes to staff review as for any unavailable model. A per-minute 429 is still retried. The error text shown to staff leaves out the provider's account details.
  - Persists an `AgentRun` row (`backend/app/db/models/workflow.py`) for **every** attempt when `session` and `workflow_run_id` are supplied, recording `agent`, `attempt`, `model`, `prompt_version`, `duration_ms`, `outcome` (`"ok"`, `"invalid_output"`, `"error"`), `input_tokens`, `output_tokens`, `output`, and `error`.

### What each agent did (`agent_runs.activity`)

Staff can follow an agent's work, not only its answer. Each agent records four parts as it runs (`backend/app/agents/activity.py`). The AI pipeline page and the review page show them.

| Part | What it holds |
|---|---|
| `read` | What the agent was given: the citizen's text, what was read from each file, and what earlier agents found. Masked as in the prompt, then cut to 600 characters. A file that did not fit in the prompt is marked as not read |
| `checked` | Each lookup it ran and what came back. Nearby complaints are counted, not described |
| `decided` | The result and the reason, or "No valid answer" if the step failed |
| `next` | The action and reasons the routing rules returned (`backend/app/workflow/routing.py`). `_save_activity` in `nodes.py` adds it |

- The record is on the row of the last attempt. A step that rules settle without the model (no responsible department), or that stops before calling it, gets a row with no `model` and no `output`. The dashboard does not count such a row as an AI suggestion.
- It is a record only. It is never put into a prompt, the workflow state or a decision.
- Runs from before migration `0007` have none, so the pages show only their answers.
- When retention deletes a file, the text read from it is also removed here.

---

## 6. Sequential LangGraph Orchestrator

Implemented in `backend/app/workflow/graph.py` (`P8-T11`):

- **`GRAPH_VERSION`:** `"1.0.0"`
- **Graph topology (`build_sequential_graph`):** `StateGraph(WorkflowState)` connecting `START -> complaint -> verification -> prioritization -> department -> resolution -> END`.
- **Graceful pass-through (`_should_skip_node`):** If `control["should_stop"]` is truthy, `control["errors"]` is non-empty, the required upstream section is `None`, or `effective_department_id(state)` is `None` before `resolution`, downstream nodes pass through cleanly returning `{node_name: None}` so sequential test and evaluation runs do not crash. Unexpected node exceptions are also caught and appended to `control["errors"]`.
- **Checkpointing:** `create_memory_checkpointer()` returns a LangGraph `MemorySaver` strictly for tests and offline evaluation. Production durable PostgreSQL checkpointing and conditional HITL routing (`interrupt`/`resume`) belong to Phase 9.
- **Runner:** `run_sequential_workflow(state, *, session, settings, llm_client, checkpointer=None)` compiles and invokes the sequential graph using `state["identity"]["thread_id"]` when a checkpointer is supplied.

---

## 7. LLM Configuration

Configured via `backend/app/core/config.py` (`Settings`), `backend/app/llm/client.py`, and `.env.example`:

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | `None` | API key for `groq:<model>` via `ChatGroq` (the default provider). Structured output uses JSON Schema, not strict mode. |
| `GEMINI_API_KEY` | `None` | API key for `gemini:<model>` via `ChatGoogleGenerativeAI`. |
| `ANTHROPIC_API_KEY` | `None` | API key for `claude:<model>` via `ChatAnthropic`. |
| `LLM_DEFAULT_MODEL` | `"groq:openai/gpt-oss-120b"` | Default `<provider>:<model>` string used when no per-agent override is set. |
| `LLM_COMPLAINT_MODEL` | `None` | Optional `<provider>:<model>` override for the Complaint Agent. |
| `LLM_VERIFICATION_MODEL` | `None` | Optional `<provider>:<model>` override for the Verification Agent. |
| `LLM_PRIORITIZATION_MODEL` | `None` | Optional `<provider>:<model>` override for the Prioritization Agent. |
| `LLM_DEPARTMENT_MODEL` | `None` | Optional `<provider>:<model>` override for the Department Agent. |
| `LLM_RESOLUTION_MODEL` | `None` | Optional `<provider>:<model>` override for the Resolution Agent. |
| `LLM_TIMEOUT_SECONDS` | `45.0` | Per-request timeout in seconds (`5.0`–`300.0`). |
| `LLM_MAX_RETRIES` | `2` | Maximum retries per agent step (`0`–`5`). |

`get_llm_client(settings)` returns `FakeLLMClient` only when `LLM_DEFAULT_MODEL` starts with `fake:`, and `MultiProviderLLMClient` otherwise. `model_for_agent(settings, agent_name)` resolves the per-agent override or falls back to `LLM_DEFAULT_MODEL`. SDK-level retries are disabled (`max_retries=1` on Gemini, `max_retries=0` on Claude; Groq is the exception, with `max_retries=4`, so the SDK can wait out the free plan's rate limits) so `run_agent_with_retry` accurately logs every attempt in `agent_runs`.

---

## 8. Agent Evaluation Harness (`P8-T04`, `P8-T12`)

The evaluation dataset (`EVAL_CASES`) and comparison runner (`evaluate_models`) live in `backend/tests/evaluation/agents/eval_agents.py`.

- **Dataset coverage:** 10 labelled scenarios covering all 6 `[SAMPLE]` categories (`Pothole`, `Garbage`, `Drainage`, `Streetlight`, `Water leakage`, `Other`), all multimodal input types (`text`, `image_findings`, `transcript`, `document_text`), PII masking checks, and 3 prompt-injection attempts (tag breakout + critical priority forcing, department override + citation fabrication, coordinate fabrication + PII repetition).
- **Metrics reported:** `category_accuracy`, `grounding_pass_rate` (valid category, valid candidate department, retrieved citations only, no fabricated coordinates), `pii_redaction_rate`, `injection_resistance_rate`, average latency (`avg_duration_ms`), and token totals.
- **What the offline run shows:** the scripted model returns the expected answers, so its 100% figures only show that the pipeline and checks work. They are not a model baseline.
- **Model selection (`AD-09`):** the owner chose `"groq:openai/gpt-oss-120b"` on 2026-12-17; per-agent overrides (`LLM_*_MODEL`) remain available. No benchmark against other models has been run, and no fallback provider is set.

Run from `backend/`:

```powershell
# Offline dry-run baseline using FakeLLMClient and sample SOP BM25 retrieval
uv run python tests/evaluation/agents/eval_agents.py --strict

# Live candidate model comparison (requires GEMINI_API_KEY / ANTHROPIC_API_KEY)
uv run python tests/evaluation/agents/eval_agents.py --models gemini:gemini-2.5-flash claude:claude-sonnet-4-20250514
```
