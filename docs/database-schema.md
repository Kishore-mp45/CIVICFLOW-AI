# Database schema

Status: Phase 4. The schema for the whole MVP exists, is built by migrations, and is tested.
Only the identity tables (users, departments, audit trail) are used by running code so far;
the rest wait for the phases that fill them. The table definitions are in
`backend/app/db/models/`, and the history of changes is in `backend/migrations/versions/`.

**28 tables** (plus Alembic's own `alembic_version`), 50 foreign keys, 39 check constraints,
89 indexes (2 spatial, 5 partial unique), 2 reference-number sequences, 1 trigger set.

## Requirements

- PostgreSQL 16 or newer (developed on 18) with the **PostGIS** extension (developed on 3.7).
- PostGIS must be enabled in each database once, by the database administrator:
  `CREATE EXTENSION postgis;`. The migration also runs `CREATE EXTENSION IF NOT EXISTS`,
  which only needs administrator rights if the extension is not already there.
- Check a database with `uv run python scripts/check_database.py` (from `backend/`).

## How it fits together

```mermaid
erDiagram
    users ||--o{ complaints : "files (citizen)"
    departments ||--o{ users : "employs (officers)"
    categories ||--o{ complaints : classifies
    administrative_areas ||--o{ complaints : contains
    administrative_areas ||--o{ administrative_areas : "parent of"
    categories ||--o{ department_responsibilities : ""
    departments ||--o{ department_responsibilities : ""
    complaints ||--o{ complaints : "primary of duplicates"
    complaints ||--o{ complaint_files : has
    complaint_files ||--o{ file_extractions : produces
    complaints ||--o{ complaint_events : "timeline"
    complaints ||--o{ information_requests : ""
    complaints ||--o{ duplicate_candidates : ""
    complaints ||--o| feedback : ""
    complaints ||--o{ workflow_runs : "processed by"
    workflow_runs ||--o{ agent_runs : records
    complaints ||--o{ review_tasks : ""
    complaints ||--o{ priority_assessments : "scored by"
    config_versions ||--o{ priority_assessments : "used by"
    complaints ||--o{ work_orders : generates
    departments ||--o{ work_orders : handles
    work_orders ||--o{ work_order_notes : ""
    work_orders ||--o{ work_order_citations : cites
    policy_chunks ||--o{ work_order_citations : "cited in"
    policy_documents ||--o{ policy_versions : ""
    policy_versions ||--o{ policy_chunks : "split into"
    users ||--o{ notifications : receives
```

Three stores hold three kinds of data (SYSTEM_ARCHITECTURE.md, Section 12.1): PostgreSQL holds
the records (this document), ChromaDB holds policy vectors (rebuildable from `policy_chunks`),
and file storage holds uploaded files (described here only by `complaint_files` and
`policy_versions`). No file content is stored in PostgreSQL.

## Conventions

| Topic | Rule |
|---|---|
| Keys | `bigint` identity columns. Public references use sequences (below), not these ids |
| Times | `timestamptz`, stored in UTC. `created_at` on every table; `updated_at` where rows change |
| Statuses | Text columns with a `CHECK` listing the allowed values (`models/constants.py`) |
| Names | Constraints and indexes follow a fixed naming convention (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`) |
| Reference data | Deactivated with `is_active`, never deleted |
| Location | `geometry(Point, 4326)` for complaints, `geometry(MultiPolygon, 4326)` for areas |
| Coordinates | **Longitude first** in the database, in GeoJSON and in PostGIS. Leaflet uses latitude first, so the frontend converts in one place |
| Deduplication | `dedupe_key` columns (unique) make repeated steps safe: jobs, information requests, review tasks, notifications |

**Reference numbers** come from sequences, so they never repeat and never change:
complaints `CF-000001`, work orders `WO-000001`. The format is `[Proposed]`.

## Tables

### Identity and audit (migration M01)

| Table | Purpose and key columns |
|---|---|
| `users` | `email` (lower case, unique), `password_hash` (**null** until the user sets a password with a reset code), `role`, `department_id` (officers only), `is_active`, `token_version` |
| `departments` | `name` (unique), `is_active` |
| `audit_logs` | Append-only record of actions: `actor_id`, `action`, `entity_type`, `entity_id`, `before`/`after` (JSON), `reason`, `request_id` |
| `rate_limits` | Attempt counters for login, registration and password reset |
| `password_reset_tokens` | Hash of an Admin-issued single-use code, with expiry and use time |

### Reference data and configuration (M02)

| Table | Purpose and key columns |
|---|---|
| `categories` | `name` (unique), `description`, `sort_order`, `is_active` |
| `administrative_areas` | City, district, zone or ward: `area_type`, `name`, `parent_id`, `boundary` (MultiPolygon, must be valid), `is_active` |
| `department_responsibilities` | Which `department_id` handles a `category_id`, optionally only in one `area_id` |
| `config_versions` | Versioned scoring weights, review thresholds and duplicate limits (`kind`, `version`, `content` JSON, `is_active`, `is_sample`) |

### Complaints (M03)

| Table | Purpose and key columns |
|---|---|
| `complaints` | `reference`, `citizen_id`, `status` (11 values), `description` (max 5000), `suggested_category_id`, `category_id`, `location`, `location_source` (map pin, device, geocoded), `location_accuracy_m`, `address_text`, `area_id`, `priority_level`, `priority_score`, `primary_complaint_id`, `idempotency_key` |
| `complaint_files` | Describes an uploaded file: random `storage_key`, `original_name`, `content_type`, `media_kind`, `size_bytes`, `checksum_sha256`, `purpose` (complaint or completion evidence), optional `work_order_id` |
| `file_extractions` | What was read from a file: `kind` (photo findings, transcript, document text), `content`, `data`, `language`, `quality_flags`, `processor` |
| `complaint_events` | The timeline: `event_type`, `from_status`, `to_status`, `actor_id`, `message`, `visibility` (public or internal) |
| `information_requests` | A question to the citizen: `question`, `status`, `reply`, `deadline_at`, `dedupe_key` |
| `duplicate_candidates` | A possible duplicate: `candidate_id`, `distance_m`, `candidate_is_open` (closed matches are information only), `comparison`, staff `decision` |
| `feedback` | One rating (1 to 5) and comment per complaint |
| `notifications` | In-app messages: `user_id`, `event_type`, `message`, `read_at`, `dedupe_key` |
| `jobs` | The background job queue: `job_type`, `payload`, `status`, `attempts`, `run_after`, lock fields, `dedupe_key` |

### Policy knowledge (M04)

| Table | Purpose and key columns |
|---|---|
| `policy_documents` | `title` (unique) |
| `policy_versions` | One uploaded version: file details, indexing `status`, `is_active`, `embedding_model`. Only an `indexed` version can be active, and a document has at most one active version |
| `policy_chunks` | A passage: `chunk_index`, `text`, `heading_path`, `section`, `page_start`, `page_end`. The vector index refers to a chunk by its `id` |

### AI workflow (M05)

| Table | Purpose and key columns |
|---|---|
| `workflow_runs` | One pass through the agents: `thread_id` (names the saved checkpoints), `graph_version`, `status`, `current_step`. A complaint has at most one run in progress |
| `agent_runs` | Each agent call: `agent`, `attempt`, `model`, `prompt_version`, `duration_ms`, `outcome`, token counts, the validated `output`, and `activity` (what the agent read, checked and decided, and what came next; see `agents.md`) |
| `review_tasks` | A request for a human decision: `reasons`, `status`, `decision`, `edits`, `reviewer_id`, `dedupe_key`. A decided task must record decision, reviewer and time |
| `priority_assessments` | A calculated priority: every factor with its value and weight (`factors`), `config_version_id`, `score`, `level`, `is_current`, and an optional staff override with who, when and why |

### Work orders (M06)

| Table | Purpose and key columns |
|---|---|
| `work_orders` | `reference`, `complaint_id`, `department_id`, `status` (open, in progress, completed, cancelled), `title`, `summary`, `recommended_actions`, `priority_level`, `target_date` (empty until SLA rules are confirmed), `resolution_note`, `return_reason` |
| `work_order_notes` | `body` with `visibility` (public or internal) |
| `work_order_citations` | The policy passages that support a work order |

LangGraph's checkpoint tables are **not** here. The library creates them in its own schema in
Phase 9.

## Integrity rules enforced by the database

| Rule | How |
|---|---|
| Only officers have a department, and every officer has one | Check on `users` |
| Audit entries can never change or disappear | Trigger blocks `UPDATE`, `DELETE` and `TRUNCATE` on `audit_logs` |
| One active work order per complaint | Partial unique index on `work_orders` (`OPEN`, `IN_PROGRESS`) |
| One work order per workflow run | Unique constraint |
| One active workflow run per complaint | Partial unique index on `workflow_runs` (`running`, `waiting`) |
| The same submission twice creates one complaint | Unique `(citizen_id, idempotency_key)` |
| A complaint cannot duplicate itself | Check on `complaints` and `duplicate_candidates` |
| A completed work order has a resolution note | Check on `work_orders` |
| A decided review records decision, reviewer and time | Check on `review_tasks` |
| An override records who, when and why | Check on `priority_assessments` |
| Only one current priority assessment per complaint | Partial unique index |
| Only an indexed policy version can be active; one active per document | Check and partial unique index |
| One active configuration version per kind | Partial unique index on `config_versions` |
| Boundaries are valid shapes, and every location is SRID 4326 | Check `ST_IsValid`, and the column type |
| A repeated step cannot create a second job, request, review or notification | Unique `dedupe_key` |
| Ratings are 1 to 5; scores are 0 to 100; sizes are positive | Checks |

Rules that need more than one row (for example "complaint and work order status agree")
are kept by the services, inside one transaction, and tested there.

## Spatial indexes

`complaints.location` and `administrative_areas.boundary` have GiST indexes. The tests confirm
that PostgreSQL can use them for map-window and "which area is this point in" queries. Use
`ST_Covers`, not `ST_Within`, for the second one, so a point exactly on a boundary still counts as
inside. Distances in metres (Phase 6) should use `geography` casts or `ST_DWithin` on geography.

PostGIS 3.7 promotes a single polygon to a multipolygon on insert, so the boundary column always
holds one geometry type.

## Differences from SYSTEM_ARCHITECTURE.md, Section 12

The architecture listed key content only. Where the build needed more, this schema adds:

- `users.password_hash` is nullable (accounts made by an Admin start without a password).
- `rate_limits` and `password_reset_tokens` (conflict C-06).
- `complaint_events.visibility`, `duplicate_candidates.candidate_is_open` (conflict C-04),
  `priority_assessments.is_current`, `config_versions.is_sample` (rule BR-16),
  `policy_versions` file and indexing columns, and `dedupe_key` columns for safe repeats.
- `sensitive_places` is **not** created. The architecture says to add it only if the municipality
  supplies that data (PC-05).

## Rebuilding

```bash
cd backend
uv run alembic upgrade head          # build or update
uv run alembic downgrade base        # remove everything the application created
uv run python scripts/check_database.py
```

Downgrading leaves the PostGIS extension in place, because the whole database shares it.
The test suite rebuilds the `_test` database from nothing on every run.

## Still open

- Retention periods and deletion of personal data (PC-16). Complaint text, files and checkpoints
  all contain personal data.
- The final status names and complaint reference format are proposals.
- Which administrative levels exist depends on the official data (PC-03); `area_type` is free text
  for that reason.
