# API reference (implemented so far)

Status: Phase 9. This file lists endpoints that exist in the backend. While the backend runs in development, an interactive version is at
`http://localhost:8000/api/docs` (it is switched off in production).

All paths start with `/api/v1`. Bodies are JSON. Times are UTC.

## How requests are authenticated

1. `POST /auth/login` sets two cookies:
   - `civicflow_session`: the login token. `HttpOnly`, so page scripts cannot read it.
   - `csrf_token`: readable on purpose. The frontend copies it into the `X-CSRF-Token`
     header on every request that changes data.
2. The browser sends the cookies automatically (`withCredentials`).
3. Requests that change data (`POST`, `PUT`, `PATCH`, `DELETE`) from a signed-in user must
   include `X-CSRF-Token` with the value of the `csrf_token` cookie. Reads do not need it.
4. If a browser sends an `Origin` header, it must be one of `ALLOWED_ORIGINS`.

The login token is checked against the database on every request, so a role change,
deactivation or password change applies at once.

## Errors

Every error has the same shape:

```json
{ "code": "validation_error", "message": "Some details need fixing.",
  "fields": { "email": "Enter a valid email address, such as name@example.com." },
  "request_id": "3cd926952ab84c9ea815fdaad425bce7" }
```

`fields` is empty unless a specific input is at fault. The same ID is in the `X-Request-ID`
response header and in the server logs. Quote it when reporting a problem.

| Status | `code` values | Meaning |
|---|---|---|
| 400 | `invalid_code` | Reset code wrong, used or expired |
| 401 | `not_authenticated`, `invalid_credentials` | Not signed in; wrong email or password |
| 403 | `forbidden`, `csrf_failed` | Role not allowed; missing or wrong CSRF header, or a request from another site |
| 404 | `not_found` | No such address or record |
| 405 | `method_not_allowed` | |
| 409 | `email_taken`, `last_admin`, `cannot_demote_self`, `user_inactive`, `admin_exists` | The change conflicts with the current state |
| 422 | `validation_error` | Input is invalid; see `fields` |
| 429 | `rate_limited` | Too many attempts. `Retry-After` says how many seconds to wait |
| 500 | `internal_error` | Unexpected. Nothing internal is revealed |

## Health

| Request | Result |
|---|---|
| `GET /health` | `200 {"status":"ok"}`: the service is running |
| `GET /health/ready` | `200` when the database answers, otherwise `503 {"status":"unavailable"}` |

## Authentication

| Request | Body | Success |
|---|---|---|
| `POST /auth/register` | `{ email, password }` | `201` the new user. Creates a **citizen**; does not sign in |
| `POST /auth/login` | `{ email, password }` | `200` the user, plus both cookies |
| `POST /auth/logout` | none | `204`. Clears both cookies. Works when already signed out |
| `GET /auth/me` | none | `200` the signed-in user |
| `POST /auth/password-reset` | `{ code, new_password }` | `204`. Uses a code from an Admin |

The user object is `{ id, email, role, department_id }`. `role` is one of `citizen`,
`staff`, `officer`, `admin`. `department_id` is set only for officers.

Passwords must be 8 to 128 characters (`[Proposed]`, final rules are still open).
Emails are stored in lower case.

## Admin: users

All need the `manage_users` permission (Admin only). They return `403` for other roles.

| Request | Notes |
|---|---|
| `GET /admin/users` | Query: `role`, `is_active`, `q` (part of an email), `page` (from 1), `page_size` (1 to 100, default 25). Returns `{ items, total, page, page_size }` |
| `POST /admin/users` | Body `{ email, role, department_id? }`. Returns `201 { user, reset_code, reset_code_expires_at }`. The account has **no password**; the one-time code lets the person choose one on the reset page. The code is shown only in this response |
| `GET /admin/users/{id}` | One user |
| `PATCH /admin/users/{id}` | Body: any of `role`, `department_id`, `is_active`. Ends the user's current logins. Officers need an active department; other roles must have none. Refused for the last active Admin (`last_admin`) or when removing your own Admin role (`cannot_demote_self`) |
| `POST /admin/users/{id}/reset-code` | `201 { code, expires_at }`. Replaces any earlier unused code. Not allowed for deactivated users |

An admin user object adds `is_active` and `created_at`.

### Reset codes

Format `K7MQ-2XRD-9TPA` (12 characters, 60 bits). Single use, valid for
`RESET_CODE_EXPIRY_MINUTES` (default 60). Spaces, dashes and case are ignored when typed.
Only a hash is stored. An Admin passes the code to the person outside the system
(for example by phone), because no email or SMS channel is approved yet.

## Complaints

All need a signed-in user. What each role sees follows its scope (citizens: their own; staff and
admins: all; officers: their department's). A complaint outside your scope is simply "not found".

| Request | Notes |
|---|---|
| `POST /complaints` | **Citizens only.** `multipart/form-data`. Header `Idempotency-Key` (8 to 64 letters, digits, `-`, `_`) is required; use one per form attempt and reuse it when retrying. Fields: `description`, `latitude`, `longitude`, `location_source` (`map_pin`, `device`, `geocoded`), `location_accuracy_m`, `address_text`, `suggested_category_id`, `privacy_consent` (must be `true`; otherwise `422`), and any number of `files`. A description or at least one file is needed. `201` with the complaint; `200` with the same complaint if the key was already used |
| `GET /complaints` | Query: `status` (repeatable), `category_id`, `q`, `page`, `page_size`. Returns `{ items, total, page, page_size }`, newest first |
| `GET /complaints/{id}` | The complaint with its location, files, `(for staff roles only)` priority, `open_information_request` (`{ id, question, created_at }` when an info request is open), and `primary_complaint` (`{ id, reference, status, updated_at }` — no PII — when linked as a duplicate) |
| `GET /complaints/{id}/timeline` | Events, oldest first. Citizens see only public ones. Each event also carries `actor_role` and `actor_department` (never a name or email) |
| `POST /complaints/{id}/information-reply` | **Citizens only** (own complaint in `NEEDS_INFO`). `multipart/form-data` with `reply` and optional `files` (at least one required). Closes the open `InformationRequest`, moves the complaint to `PROCESSING`, and queues workflow resumption |
| `POST /complaints/{id}/withdraw` | Citizen, own complaint. Cancels active workflow runs, open review tasks, and open information requests in the same transaction. `409 work_assigned` once work has been assigned |
| `GET /files/{id}` | Downloads a file of a visible complaint. The content type comes from our record, never from the upload |

Upload problems are `422` with `fields.files` saying which file and why. Codes: `empty_file`,
`unsupported_type`, `type_mismatch`, `corrupt_file`, `too_many_files`, `too_large`, `too_long`,
`too_many_pages`, `encrypted`, `active_content`. See `docs/multimodal-processing.md` for the limits.

A complaint is `SUBMITTED` when saved. The background worker moves it to `PROCESSING` within seconds.

## Categories

| Request | Notes |
|---|---|
| `GET /categories` | Any signed-in user. The active categories, ordered by `sort_order` then name: `[{ id, name, description }]` |

## Admin: reference data

All need the `manage_reference_data` permission (Admin only). Nothing is ever deleted; items are
deactivated with `is_active: false`. Names are trimmed and must be unique whatever the capitals
(`409 name_taken`, with the message beside the `name` field).

| Request | Notes |
|---|---|
| `GET /admin/categories` | All categories, including inactive ones |
| `POST /admin/categories` | `{ name, description?, sort_order? }` |
| `PATCH /admin/categories/{id}` | Any of `name`, `description` (null clears it), `sort_order`, `is_active` |
| `GET /admin/departments` | All departments |
| `POST /admin/departments` | `{ name }` |
| `PATCH /admin/departments/{id}` | `name` or `is_active`. Deactivating is refused (`409 department_in_use`) while the department has open or in-progress work orders |
| `GET /admin/department-responsibilities` | Query: `category_id`, `department_id`, `include_inactive` |
| `POST /admin/department-responsibilities` | `{ category_id, department_id, area_id? }`. The category, department and area must exist and be active (`422` names the field). The same combination twice is `409 responsibility_exists` |
| `PATCH /admin/department-responsibilities/{id}` | `{ is_active }` |

A change that changes nothing is accepted and leaves no audit entry. Real changes are audited
with before and after values.

## Admin: configuration

Scoring weights, review thresholds and duplicate limits are **versioned**. Saving new values
creates the next version and makes it active; earlier versions are kept unchanged, and every
calculated priority records the version it used. Kinds: `scoring`, `review`, `duplicates`.

| Request | Notes |
|---|---|
| `GET /admin/config` | `{ scoring, review, duplicates }`: the active version of each, or `null` if none is set |
| `GET /admin/config/{kind}/versions` | Every version, newest first |
| `POST /admin/config/{kind}` | `{ content, note? }`. `201` with the new version. Invalid values are `422` with the path of each problem, such as `content.level_boundaries` |

The values are `[Proposed]` shapes; the municipality decides the real factors and weights (PC-05).
Values saved through the API are never flagged as sample. Sample values come only from the
development seed, and the application refuses to start in production while they are active.

## Rate limits

Counted per window of `RATE_LIMIT_WINDOW_MINUTES` (default 15). `[Proposed]` values:

| Endpoint | Per address | Per account |
|---|---|---|
| `/auth/login` | 30 | 10 |
| `/auth/register` | 30 | n/a |
| `/auth/password-reset` | 30 | n/a |

Every attempt counts, including successful ones. A refused attempt returns `429`.

## Permission matrix

The matrix is defined once in `backend/app/core/permissions.py` and tested cell by cell.
See `PROJECT_REQUIREMENTS.md`, Section 7. Endpoints enforce permissions via `require_permission(...)` and apply row-level scope (`OWN`, `DEPARTMENT`, `ALL`).

## Staff reviews (HITL)

All `/reviews/*` endpoints require `Permission.DECIDE_REVIEW_TASKS` (Staff or Admin). Confirming a duplicate (`decision="confirm_duplicate"`) additionally requires `Permission.REJECT_OR_CONFIRM_DUPLICATE`.

| Request | Notes |
|---|---|
| `GET /reviews` | Query: `status` (`open`, `decided`, `cancelled`, `all`; default `open`), `page` (from 1), `page_size` (1 to 100, default 20). Returns `{ items, total, page, page_size }` ordered with `possible_hazard` first, then oldest first |
| `GET /reviews/{review_id}` | Full review context: `review`, `complaint`, `files`, `extractions`, `agent_runs`, `agent_outputs`, resolved RAG `citations`, `priority_assessment`, `duplicate_candidates`, `nearby_context` (`open` and `closed`), `information_requests`, `available_categories`, and `available_departments` |
| `POST /reviews/{review_id}/decision` | Body `{ decision, reason?, edits?, primary_complaint_id?, question?, department_id?, work_order_title?, work_order_summary? }` where `decision` is `approve`, `edit`, `reject`, `confirm_duplicate`, `request_information`, `assign_manually`, or `decline_reopen`. Returns `200` `ReviewTaskOut`; `409 already_decided` if not open; `422 validation_error` on invalid inputs/edits |
| `GET /workflow/runs` | Staff, Officer (department-scoped), or Admin (`VIEW_AI_OUTPUT`). Lists recent workflow runs with completed agent count (`0..5`). |
| `GET /workflow/complaints/{complaint_id}/trace` | Staff, Officer (department-scoped), or Admin (`VIEW_AI_OUTPUT`). Ordered 5-stage sequential trace (`complaint`, `verification`, `prioritization`, `department`, `resolution`) with status, timing, tokens, and outputs. |
| `POST /workflow/complaints/{complaint_id}/simulate` | Staff or Admin (`DECIDE_REVIEW_TASKS`). Runs a synthetic sequential 5-agent pass for demo/inspection without external LLM keys. |

## GIS and geocoding

All `/geo/*` endpoints require an authenticated session.

| Request | Notes |
|---|---|
| `GET /geo/search?q=<query>&limit=5` | Searches addresses via the configured geocoder (max `limit` 20). Returns `{ results, attribution }` or `503`/`504` on geocoder failure. |
| `GET /geo/reverse?lat=<lat>&lon=<lon>` | Reverse-geocodes WGS 84 coordinates. Returns `{ result, attribution }`. |
| `GET /geo/jurisdiction?lat=<lat>&lon=<lon>&accuracy_m=<m>` | Checks active PostGIS boundaries and returns `{ status, area_id, area_name, area_type, message }` (`status` is `found`, `outside`, or `unclear`). |

## Policy knowledge base (RAG)

| Request | Notes |
|---|---|
| `GET /admin/policies` | Admin only. Lists policy documents and all uploaded versions. |
| `POST /admin/policies` | Admin only. Multipart upload (`title`, `version_label`, `file` PDF/DOCX); starts inactive (`status="uploaded"`) and queues indexing (`201`). |
| `GET /admin/policies/{document_id}/versions` | Admin only. Lists versions for one policy document. |
| `POST /admin/policies/versions/{version_id}/activate` | Admin only. Activates an `"indexed"` version and deactivates any prior active version in one transaction. |
| `POST /admin/policies/versions/{version_id}/deactivate` | Admin only. Withdraws the active version from retrieval (`409` if it is not active). |
| `POST /admin/policies/versions/{version_id}/reindex` | Admin only. Re-queues indexing for a version. |
| `GET /policies/citations/{chunk_id}` | Staff, Officer, or Admin. Returns `{ chunk_id, document_id, document_title, version_id, version_label, section, heading_path, page_start, page_end, text }`. |

## Work orders, feedback and overrides

| Request | Notes |
|---|---|
| `GET /work-orders` | Staff/Admin (all) or Officer (department scope). Filter by `status`, `department_id`, `complaint_id`, `priority_level`, `sort`. |
| `GET /work-orders/{work_order_id}` | Scoped detail with complaint info, original/completion files, notes, citations, and priority assessment. Staff and Admin also get `available_departments`. |
| `POST /work-orders/{work_order_id}/start` | Officer only (`OPEN -> IN_PROGRESS`, complaint `ASSIGNED -> IN_PROGRESS`). |
| `POST /work-orders/{work_order_id}/notes` | Add `internal` or `public` work order note. |
| `POST /work-orders/{work_order_id}/inspection` | Officer only, own department, open or in-progress work order. Body `{ ratings: { factor: "none"/"low"/"medium"/"high" } }`; only unknown factors are accepted; recalculates priority and writes an audit entry. |
| `POST /work-orders/{work_order_id}/complete` | Officer only. Multipart `resolution_note` (required) + optional `photo` (`purpose="completion_evidence"`). |
| `POST /work-orders/{work_order_id}/return` | Officer only. Body `{ reason }`; cancels work order and opens staff review. |
| `POST /complaints/{complaint_id}/close` | Citizen owner, Staff, or Admin (`RESOLVED -> CLOSED`); any other status returns 409. |
| `POST /complaints/{complaint_id}/reopen` | Citizen owner (`RESOLVED -> UNDER_REVIEW` with required `reason`). |
| `GET /complaints/{complaint_id}/feedback` | Returns submitted `FeedbackOut` or `null`. |
| `POST /complaints/{complaint_id}/feedback` | Citizen owner (`1..5` rating + optional `comment`, once per complaint). |
| `POST /complaints/{complaint_id}/override` | Staff/Admin. Override `category_id`, `priority_level`, or `department_id` with required `reason`. 409 `review_in_progress` while an AI run is paused and there is no work order. |
| `POST /complaints/{complaint_id}/manual-assign` | Staff/Admin. Creates a new `OPEN` work order and moves `UNDER_REVIEW -> ASSIGNED`. |

## Analytics, map, notifications and audit

| Request | Notes |
|---|---|
| `GET /analytics/dashboard` | Staff, Officer (department scope), or Admin. Optional `date_from`, `date_to`. |
| `GET /geo/complaints` | Scoped GeoJSON `FeatureCollection` filtered by bbox, `status`, `category_id`, `priority_level`, `limit` (max 500). No citizen PII. |
| `GET /notifications` | Signed-in user's notifications (`unread_only`, `page`, `page_size`). |
| `GET /notifications/unread-count` | `{ unread_count }` for the signed-in user. |
| `POST /notifications/read-all` | Marks all of the signed-in user's unread notifications read. Returns `{ updated }`. |
| `POST /notifications/{notification_id}/read` | Marks one notification read. |
| `GET /admin/audit` | Admin only. Search `audit_logs` by `complaint_id`, `actor_id`, `action`, `date_from`, `date_to`. |

### Phase 11 parameters

- `GET /analytics/dashboard`, `/geo/complaints`, `/admin/audit`: `date_from` and `date_to` are dates (`YYYY-MM-DD`), both included.
- `GET /admin/audit`: also `complaint_reference` and `actor_email` (part of an address).
- `GET /geo/complaints`: the response has `truncated`.
- `POST /workflow/complaints/{id}/simulate`: development only; returns a preview with `simulated: true` and saves nothing.
