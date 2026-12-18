# Analytics, Complaint Map, Notifications, Administration and Audit

## Dashboard (`GET /api/v1/analytics/dashboard`, `FR-50` to `FR-54`)

Every figure describes the **complaints submitted in the selected date range** that the user may see. Officers see complaints their department holds or has held; Staff and Admin see all.

| Figure | Meaning |
|---|---|
| Total, open backlog | Backlog excludes resolved, closed, rejected, duplicate and withdrawn |
| By status, category, priority, day | Counts; a day is an Indian (IST) calendar day, as are the date filters |
| By department | The latest work order that was not returned; otherwise "Unassigned" (not shown to officers) |
| Median assignment, resolution | Submission to first work order; submission to last completion |
| Review rate | Workflow runs with a review task, out of all runs |
| Override rate, by agent | Complaints where staff changed an agent's result, out of complaints with a run. Counted only when that agent produced a result, so manual assignment after an AI failure is not an override |
| Returned work orders | Returned by an officer |

Date filters are whole days and include both ends. Each chart has a data table.

## Complaint map (`GET /api/v1/geo/complaints`)

Scoped GeoJSON, filtered by status, category, priority, date range and bounding box. The page asks for up to 500 markers and says when more matched (`truncated`). Markers carry no citizen details. The page also lists the mapped complaints as text. The page does not send a bounding box.

## Notifications (`FR-46`)

The lifecycle service creates one per status change for the citizen, in the same transaction. Staff get one when linked duplicates return to review. A department's active officers are told when a work order is assigned to it, or moved to it by a staff override.

## Administration

- **Users:** create, change role or department, activate, deactivate, reset code.
- **Categories and departments:** create, rename, activate, deactivate.
- **Who handles what:** map a category to a department (`FR-57`). The page creates city-wide mappings; area-specific ones can only be made through the API.
- **Configuration:** edited as JSON; each publish is a new version.

## Audit search (`GET /api/v1/admin/audit`, `FR-60`)

Admin only. Filters: complaint (ID or reference), user (ID or email), action, date range. Read only.

## Pipeline page

Shows real workflow records only. Pick a complaint to see what each of the five agents read, checked and decided, and where the complaint went next. The model's full answer is one click away. Runs from before steps were recorded show only that answer. `docs/agents.md`, Section 5, describes the record.
