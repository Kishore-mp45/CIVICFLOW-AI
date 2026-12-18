# Human-in-the-Loop (HITL) Review & Citizen Information Requests

This document covers staff review triggers, queue prioritization, review decisions, citizen information requests, duplicate handling, and withdrawal cancellation (`P9-T03`, `P9-T05`, `P9-T08`–`P9-T14`).

For the underlying LangGraph interrupt/resume mechanics, see [langgraph.md](file:///c:/CIVICFLOW-AI/docs/langgraph.md).

---

## 1. Review Triggers & Reason Labels

A `ReviewTask` is created idempotently by `review.open_review_task` whenever deterministic routing (`backend/app/workflow/routing.py`), multimodal processing (`backend/app/processing/pipeline.py`), officer work-order return, citizen reopen request, or an unhandled workflow error (`EC-17`) requires staff attention.

When a complaint is in `PROCESSING` or `NEEDS_INFO`, opening a review task transitions it to `UNDER_REVIEW` (`T6`).

Defined in `backend/app/support/hitl/__init__.py` and `backend/app/workflow/routing.py`:

- **Safety & pilot triggers**: `urgent_hazard` (words describing danger to life; also alerts staff in the app), `possible_hazard`, `pilot_approval` / `pilot_review_all`
- **Classification & verification triggers**: `other_or_multiple_issues` / `other_category` / `possible_multiple_issues`, `contradiction` / `contradictions`, `possible_duplicate`, `location_problem` / `jurisdiction_outside` / `jurisdiction_unclear`, `details_still_missing`
- **Scoring & routing triggers**: `missing_factor`, `no_or_multiple_departments` / `no_department_match`, `low_confidence`
- **Processing & operational triggers**: `no_usable_content`, `processing_failed`, `agent_failure`, `workflow_error`, `work_order_returned`, `reopen_requested`

---

## 2. Queue Ordering & Review Context (`P9-T08`)

Implemented in `backend/app/services/review.py` and exposed at `/api/v1/reviews`:

- **Hazard-first ordering (`list_review_queue`)**: tasks with `urgent_hazard` come first (`0`), then `possible_hazard` (`1`), then all others (`2`), each ordered oldest-first by `(created_at ASC, id ASC)`.
- **Queue enrichment (`enrich_review_queue`)**: Batch-loads complaint reference, status, description, category, and priority level without N+1 queries.
- **Duplicate suggestions**: the Verification Agent's possible duplicates are stored as `pending` `duplicate_candidates` when the review opens.
- **Full review context (`get_review_detail`)**: Returns:
  - `review`: serialized `ReviewTask` (`is_hazard` flag included).
  - `complaint`: summary, category, suggested category, coordinates, jurisdiction area, priority, and `primary_complaint_id`.
  - `files` and `extractions`: uploaded media metadata and multimodal findings/transcripts/document text.
  - `agent_runs` and `agent_outputs`: per-attempt execution metadata (`outcome`, `model`, tokens, latency, errors), each agent's `activity`, and validated agent outputs.
  - `citations`: resolved `PolicyChunk` + `PolicyVersion` + `PolicyDocument` records for chunks cited by Department/Resolution agents.
  - `priority_assessment`: current `PriorityAssessment` with factor breakdown, score, level, and any staff override.
  - `duplicate_candidates` and `nearby_context`: candidate comparisons plus live open and closed nearby complaints (`search_nearby_complaints`).
  - `information_requests`: full history of citizen questions and replies.
  - `available_categories` and `available_departments`: active reference options for staff edits and manual assignment.

---

## 3. Staff & Admin Review Decisions (`P9-T08`, `P9-T09`, `P9-T10`)

`POST /api/v1/reviews/{review_id}/decision` requires `Permission.DECIDE_REVIEW_TASKS` (Staff or Admin). `decide_review_task` locks the `ReviewTask` (`FOR UPDATE`), rejects already-decided or cancelled tasks with `409 already_decided` (`EC-21`), and rejects terminal complaints with `409 invalid_transition`.

| Decision | Required Fields / Permissions | Effects & Lifecycle Transition | Workflow Resume |
|---|---|---|---|
| `approve` | Optional `edits`, `reason`; needs a paused run (see below) | Applies optional edits, marks task `decided`, transitions `UNDER_REVIEW -> PROCESSING` (`T7`). Pending duplicate suggestions are dismissed. | Enqueues `resume_workflow`. |
| `edit` | Non-empty `edits` (or `department_id` / `work_order_title` / `work_order_summary`); `reason` required if overriding `priority_level` | Validates active category/department/area, coordinates, factor ratings, and draft fields; updates models (preserving original agent outputs in `agent_runs` / `WorkflowState`); transitions `UNDER_REVIEW -> PROCESSING` (`T7`). | Enqueues `resume_workflow`; the graph picks the step to continue from. |
| `reject` | Required `reason` | Transitions `UNDER_REVIEW -> REJECTED` (`T9`, public reason) and closes active `WorkflowRun`s + open tasks/requests. | None (terminal). |
| `confirm_duplicate` | `Permission.REJECT_OR_CONFIRM_DUPLICATE`, `primary_complaint_id` (cannot be self, duplicate, rejected, or withdrawn) | Sets `complaint.primary_complaint_id`, updates `DuplicateCandidate` rows (`confirmed` / `dismissed`), transitions `UNDER_REVIEW -> DUPLICATE` (`T10`), closes active runs/open items, and recalculates the primary complaint's priority (`C-05`, updating active work order priority if not staff-overridden). | None (terminal). |
| `request_information` | Required `question` | Opens an `InformationRequest` (`dedupe_key = f"review_info:{task.id}"`, `deadline_at = None`), transitions `UNDER_REVIEW -> NEEDS_INFO` (`T8`). | Waits for citizen reply, then resumes from `wait_review` -> `open_info` -> `wait_info` -> `complaint`. |
| `assign_manually` | `department_id`, `work_order_title`, `work_order_summary` | Calls `work_order.create_manual_work_order` (`UNDER_REVIEW -> ASSIGNED`, `T12`) and closes active `WorkflowRun`s + open tasks/requests. | None (assigned). |
| `decline_reopen` | Required `reason`; only on a reopen request | Transitions `UNDER_REVIEW -> CLOSED` (`T19`, public reason) and closes active runs/open items. | None (closed). |

`approve` and `edit` are refused when they could not work: no paused AI run (processing failed, returned work order, reopen request), a missing scoring factor without a priority level, no matched department without choosing one, or a work order draft edit before a draft exists. The detail response reports `can_resume`, and the review page then hides both options. The page sends only the fields the reviewer changed.

Staff decisions and `audit.record(...)` are written in the same transaction **before** `"resume_workflow"` is enqueued (`dedupe_key = f"resume_workflow:{workflow_run_id}:{task.id}"`).

---

## 4. Citizen Information Requests & Replies (`P9-T05`, `P9-T11`, `P9-T14`)

1. **Opening an info request**:
   - Triggered automatically by `route_after_verification` when details are missing (`is_complete=False` or `missing_details` non-empty), `info_request_count == 0`, and no review trigger applies, **or** manually by staff via `decision="request_information"`.
   - `open_information_request` creates an `InformationRequest` with `status="open"` and `deadline_at=None` (pending `PC-10` deadline policy) and transitions the complaint to `NEEDS_INFO` (`T3` or `T8`).
2. **Citizen reply (`POST /api/v1/complaints/{complaint_id}/information-reply`)**:
   - Requires `Permission.ANSWER_INFORMATION_REQUESTS` (`citizen`, own complaint in `NEEDS_INFO`).
   - Accepts multipart `reply` text and/or `files` (validated with `check_files`).
   - Stores files, marks open `InformationRequest` rows `status="answered"` (`reply`, `replied_at`), transitions `NEEDS_INFO -> PROCESSING` (`T4`), records an audit entry, and enqueues `process_complaint`.
   - After `process_complaint` processes any newly uploaded files, `_enqueue_workflow_handoff` enqueues `resume_workflow` for the `"waiting"` `WorkflowRun`, merging the reply text, file parts, and file IDs into `WorkflowState["inputs"]` and restarting from `complaint`.
3. **One-auto-request escalation (`C-02`)**: If verification still reports missing details after a reply (`info_request_count > 0`), `route_after_verification` escalates to staff review with reason `details_still_missing`.

---

## 5. Duplicate Progress & Withdrawal Cancellation (`P9-T10`, `P9-T12`)

- **Duplicate complaint progress (`P9-T10`)**: `ComplaintOut.primary_complaint` returns `{ id, reference, status, updated_at }` when `primary_complaint_id` is set, giving citizens visibility into the primary complaint's progress without exposing any personal details or citizen PII.
- **Withdrawal safety (`P9-T12`, `EC-22`)**: `POST /api/v1/complaints/{complaint_id}/withdraw` transitions the complaint to `WITHDRAWN` (`T18`) and calls `review.cancel_active_workflow_for_withdrawal` in the same database transaction, cancelling any `"running"`/`"waiting"` `WorkflowRun`s, `"open"` `ReviewTask`s, and `"open"` `InformationRequest`s. Both graph nodes and `create_work_order_from_run` re-check `lifecycle.TERMINAL` so withdrawn complaints never generate work orders.
