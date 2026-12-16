# Work Order Lifecycle and Resolution

Work orders move complaints from AI/staff assignment through department execution, completion evidence, citizen confirmation, feedback, and optional reopening.

## Lifecycle transitions (`T11`–`T20`)

- **Creation (`T11` / `T12`):** `backend/app/services/work_order.py` creates one `WorkOrder(status="OPEN")` per active complaint (enforced by `ux_work_orders_one_active_per_complaint` and `uq_work_orders_workflow_run`), stores verified `WorkOrderCitation` rows, and moves the complaint to `ASSIGNED`.
- **Start (`T13`):** Department Officer starts work (`OPEN -> IN_PROGRESS`, complaint `ASSIGNED -> IN_PROGRESS`).
- **Notes:** Officers and Staff can add `internal` or `public` `WorkOrderNote` entries. Citizens never see `internal` notes.
- **Complete (`T15`):** Officer submits a required `resolution_note` and optional `photo` (`purpose="completion_evidence"`), moving the work order to `COMPLETED` and the complaint to `RESOLVED`.
- **Return (`T14`):** Officer returns a work order with a required `reason` (`CANCELLED`, complaint `UNDER_REVIEW`), opening a `ReviewTask` (`step="work_order_returned"`) for staff reassignment or manual assignment.
- **Close (`T16`) & Feedback:** Citizen or Staff closes a `RESOLVED` complaint (`CLOSED`). Any other status is refused, so closing cannot skip a review. Citizens can submit one 1–5 rating and optional comment via `POST /api/v1/complaints/{id}/feedback`.
- **Reopen (`T17` / `T19`):** Citizen requests reopening from `RESOLVED` with a required reason (`UNDER_REVIEW`), opening a `ReviewTask` (`step="reopen_request"`). Staff can manually assign a new work order (`T12`) or decline reopening (`T19` -> `CLOSED`).
- **Overrides (FR-31, FR-34):** Staff and Admins change priority, category or the active work order's department with a reason. The calculated score and level are kept beside the override. While an AI run is still paused and there is no work order, the change is refused: it belongs in the review, or approval would overwrite it.
- **Linked duplicates (EC-13, `T20`):** when a primary complaint is rejected or withdrawn, each linked duplicate is unlinked, returned to staff review (`step="duplicate_primary_closed"`) and Staff are notified. When a primary is itself marked a duplicate, its duplicates move to the new primary (BR-05).

## Screens

- **Officer** (`/officer/work-orders`): department list with status, priority and sort; start, note, complete with optional photo, return.
- **Staff and Admin** (`/staff/work-orders`): all departments; change priority, department or category with a reason; add notes; close a resolved complaint. Manual assignment is in the review page.
- **Citizen:** resolution summary and completion photo, confirm and close, one rating, request reopening.

## Locking

Every action locks the complaint before the work order, and status changes re-read the row under the lock, so simultaneous actions cannot leave the two statuses disagreeing.

## Not implemented

- Reopening limits, automatic closure (PC-10) and target dates (PC-06): waiting for confirmed rules.
- A change of department keeps the same work order, so the earlier department loses access to it. The audit log records the move.
