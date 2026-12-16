# Durable LangGraph Workflow & Checkpointing

This document describes the Phase 9 durable LangGraph orchestration, deterministic conditional routing, PostgreSQL checkpointing, and worker handoff (`P9-T01`, `P9-T02`, `P9-T04`, `P9-T05`, `P9-T06`, `P9-T07`).

For agent responsibilities, prompt guardrails, and `WorkflowState` section ownership, see [agents.md](file:///c:/CIVICFLOW-AI/docs/agents.md). For human review policies and decisions, see [hitl.md](file:///c:/CIVICFLOW-AI/docs/hitl.md).

---

## 1. Module Overview

| Module | Purpose |
|---|---|
| `backend/app/workflow/state.py` | `WorkflowState` `TypedDict`, `make_initial_state`, and staff-precedence `effective_*` resolvers. |
| `backend/app/workflow/routing.py` | Pure Python `route_after_*` evaluators, `RouteDecision`, `next_step_after_review`, and `continuation_step_for_edits`. |
| `backend/app/workflow/checkpoints.py` | `CHECKPOINT_SCHEMA = "langgraph_checkpoints"`, `libpq_dsn`, `setup_checkpoint_schema`, and `postgres_checkpointer`. |
| `backend/app/workflow/nodes.py` | `build_durable_graph` compiling the 5 agent nodes, `scoring_recalc`, `open_review`/`wait_review`, `open_info`/`wait_info`, and `create_work_order`. |
| `backend/app/workflow/runner.py` | `run_complaint_workflow`, `resume_complaint_workflow`, schema-setup cache, `WorkflowRun` lifecycle tracking, and `EC-17` error fallback. |
| `backend/app/processing/pipeline.py` | `_enqueue_workflow_handoff` queues `run_workflow` or `resume_workflow` after `process_complaint` succeeds (`"processed"`). |
| `backend/app/worker.py` | Registers `"run_workflow"` and `"resume_workflow"` handlers in `Worker.handlers`. |

---

## 2. Graph Topology (`GRAPH_VERSION = "1.0.0"`)

```mermaid
flowchart TD
    START([START]) --> complaint[complaint]
    complaint -->|review| open_review[open_review]
    complaint -->|continue| verification[verification]

    verification -->|review| open_review
    verification -->|request_info| open_info[open_info]
    verification -->|continue| prioritization[prioritization]

    prioritization -->|review| open_review
    prioritization -->|continue| department[department]

    scoring_recalc[scoring_recalc] --> department

    department -->|review| open_review
    department -->|continue| resolution[resolution]

    resolution -->|review| open_review
    resolution -->|create_work_order| create_work_order[create_work_order]

    open_review --> wait_review["wait_review (interrupt)"]
    wait_review -->|approve / edit| next_or_edited["continuation step / scoring_recalc"]
    wait_review -->|request_information| open_info
    wait_review -->|reject / confirm_duplicate / assign_manually / decline_reopen| END([END])

    open_info --> wait_info["wait_info (interrupt)"]
    wait_info -->|citizen reply| complaint

    create_work_order --> END
```

Every agent node is wrapped by `_make_durable_agent_node`:
1. Checks `_is_complaint_active(session, state)` (stops cleanly if `control["should_stop"]`, `control["terminal_decision"]`, or `Complaint.status in lifecycle.TERMINAL`).
2. Clears previous errors for that step (`_clear_step_errors`) and records `control["current_step"] = node_name`.
3. Catches any unexpected exception, rolls back, and appends an error entry to `control["errors"]` while setting `{node_name: None}` so deterministic routing escalates it to staff review (`agent_failure`).
4. Commits after the step, before the checkpoint moves on. The Complaint step also records the category, which the duplicate search needs.

---

## 3. Deterministic Conditional Routing (`routing.py`)

Routing decisions never come from an LLM. Each `route_after_*` function evaluates `WorkflowState` against the active `ReviewConfig` (falling back to `DEFAULT_REVIEW_CONFIG`: `0.7` confidence threshold per agent, `review_every_work_order=True`, `max_agent_retries=2`):

| Evaluator | Triggers Routing to `open_review` | Other Outcomes |
|---|---|---|
| `route_after_complaint` | `agent_failure`, `other_or_multiple_issues` (`category_name == "other"` or `possible_multiple_issues`), `possible_hazard`, `low_confidence` | `continue` -> `verification` |
| `route_after_verification` | `agent_failure`, `contradiction`, `possible_duplicate`, `location_problem` (`jurisdiction_status` in `{"outside", "unclear"}`), `low_confidence`, `details_still_missing` | `request_info` -> `open_info` if incomplete, `info_request_count == 0`, and no review trigger applies; else `continue` -> `prioritization` |
| `route_after_prioritization` | `agent_failure`, `missing_factor`, `possible_hazard` (unless already reviewed on complaint), `low_confidence` | `continue` -> `department` |
| `route_after_department` | `agent_failure`, `no_or_multiple_departments` (none matched, or several are responsible), `low_confidence`. A department chosen by staff settles it. | `continue` -> `resolution` |
| `route_after_resolution` | `agent_failure`, `pilot_approval` (`pilot_review_all` or `review_every_work_order`), `low_confidence` | `create_work_order` |

### Edit Continuation (`continuation_step_for_edits`)

When staff choose `edit`, `continuation_step_for_edits` picks the **earliest** step affected by the edited fields (`_STEP_ORDER`). An edit can send the run back, but never forward past a step that has not run. Approving a failed step (`agent_failure`) runs it again.

| Edited Fields | Target Node | Notes |
|---|---|---|
| `category_id`, `location`, `latitude`, `longitude`, `location_source`, `location_accuracy_m`, `address_text`, `area_id` | `verification` | Re-checks jurisdiction, completeness, and nearby duplicates. |
| `factor_ratings`, `factors` | `scoring_recalc` | Recomputes score via `services/scoring.py`, persists `PriorityAssessment`, then routes to `department`. |
| `priority_level` | `next_step_after_review(current_step)` | Keeps the calculated score and applies the staff priority override downstream. |
| `department_id` | `resolution` | Re-drafts the work order for the newly selected department. |
| `work_order_draft`, `work_order`, `work_order_title`, `work_order_summary`, `title`, `summary`, `recommended_actions`, `citations`, `notes`, `target_date` | `create_work_order` | Proceeds straight to work order creation with the edited draft. |

---

## 4. Two-Node Interrupt Pattern (`open_*` -> `wait_*`)

LangGraph re-executes an interrupted node from the start when resumed via `Command(resume=...)`. To prevent duplicate database rows or transitions:

1. **Idempotent persistence (`open_review`, `open_info`)**: Creates `ReviewTask` (`dedupe_key = f"review:{workflow_run_id}:{review_step}:{review_cycle}"`) or `InformationRequest` (`dedupe_key = f"info:{workflow_run_id}:{info_cycle}"`) and transitions complaint status before the interrupt boundary.
2. **Side-effect-free pause (`wait_review`, `wait_info`)**: Reads state and calls `langgraph.types.interrupt(...)`. On resume, it validates the payload, appends the decision or merges citizen reply inputs (`_merge_citizen_reply_into_inputs`, incrementing `info_request_count`), and returns the state update for conditional edge routing.

---

## 5. PostgreSQL Checkpointing (`checkpoints.py`)

- **Isolated schema**: `CHECKPOINT_SCHEMA = "langgraph_checkpoints"` keeps LangGraph checkpoint tables separate from `public` business records and `audit_logs`.
- **DSN normalization**: `libpq_dsn(database_url)` strips SQLAlchemy driver prefixes (`postgresql+psycopg://`, `postgresql+psycopg2://`) to `postgresql://` for `psycopg` / `PostgresSaver`.
- **Schema setup**: `setup_checkpoint_schema(database_url)` executes `CREATE SCHEMA IF NOT EXISTS langgraph_checkpoints`, sets `search_path TO langgraph_checkpoints, public`, and runs `PostgresSaver(conn).setup()`. In `runner.py`, `_ensure_checkpoint_schema` caches initialization once per DSN per process under a `threading.Lock`.
- **Thread mapping**: Each `WorkflowRun` owns a unique `thread_id` (`UUID`), passed as `{"configurable": {"thread_id": str(workflow_run.thread_id)}}`.

---

## 6. Runner, Worker Handoff & Failure Safety (`runner.py`)

1. **Handoff from multimodal processing**: When `process_complaint` returns `"processed"`, `_enqueue_workflow_handoff` checks for a `"waiting"` `WorkflowRun`. If present, it enqueues `"resume_workflow"`; otherwise `"run_workflow"` (keyed by complaint and latest answered request, so a reply after a failed run starts a new one).
2. **`run_complaint_workflow`**:
   - Locks `Complaint` (`FOR UPDATE`); returns `None` if missing or in `lifecycle.TERMINAL`.
   - Reuses an active/waiting `WorkflowRun` or creates a new `WorkflowRun(status="running", graph_version=GRAPH_VERSION)` with `make_initial_state` and `build_unified_input`.
   - Executes `build_durable_graph` under `postgres_checkpointer(settings.database_url)`.
   - Updates `WorkflowRun.status` to `"waiting"` on interrupt, `"completed"` on work order creation or terminal decision, or `"cancelled"` if withdrawn.
3. **`resume_complaint_workflow`**:
   - Locks `WorkflowRun` and `Complaint`, checks the queued `review_id`, and resumes from the saved checkpoint. A pause is answered only by the review task or information request recorded in that checkpoint, so a repeated or late job cannot apply an earlier decision to a newer review.
4. **Unhandled error safety (`EC-17`)**: If an unhandled exception escapes graph execution, `runner.py` rolls back the session, sets `WorkflowRun.status = "failed"`, and calls `review.open_review_task(..., reasons=["workflow_error"], dedupe_key=f"workflow_error:{workflow_run_id}")` so complaints are never dropped silently.
5. **Work order creation (`create_work_order`)**: Calls `work_order.create_work_order_from_run`, which locks `Complaint`, returns `None` if terminal (`EC-22`), prevents duplicate work orders per `workflow_run_id` or active complaint, creates `WorkOrder(status="OPEN")` + `WorkOrderCitation` rows, transitions the complaint to `ASSIGNED` (`T11`/`T12`), and writes an audit log entry.
