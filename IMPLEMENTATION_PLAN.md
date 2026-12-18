# CivicFlow AI: Implementation Plan

| | |
|---|---|
| **Version** | 0.1 (draft for review) |
| **Date** | 2026-12-16 |
| **Overall status** | Phases 1–11 implemented (verification & testing deferred to final step; P1-T03 licence pending) |
| **Source documents** | `CLAUDE.md`, `PROJECT_REQUIREMENTS.md` (v0.2), `SYSTEM_ARCHITECTURE.md` (v0.1) |

## Contents

- [1. How to use this plan](#1-how-to-use-this-plan)
- [2. Starting point](#2-starting-point)
- [3. Conflicts and gaps found](#3-conflicts-and-gaps-found)
- [4. Shared foundations](#4-shared-foundations)
- [5. Phase order and milestones](#5-phase-order-and-milestones)
- [Phase 1: Repository and project setup](#phase-1-repository-and-project-setup)
- [Phase 2: Frontend initialization](#phase-2-frontend-initialization)
- [Phase 3: Backend, authentication and RBAC](#phase-3-backend-authentication-and-rbac)
- [Phase 4: Database design and migrations](#phase-4-database-design-and-migrations)
- [Phase 5: Multimodal complaint ingestion](#phase-5-multimodal-complaint-ingestion)
- [Phase 6: GIS and jurisdiction lookup](#phase-6-gis-and-jurisdiction-lookup)
- [Phase 7: Municipal RAG knowledge base](#phase-7-municipal-rag-knowledge-base)
- [Phase 8: Shared state and five agents](#phase-8-shared-state-and-five-agents)
- [Phase 9: Routing, checkpointing and HITL](#phase-9-routing-checkpointing-and-hitl)
- [Phase 10: Work order lifecycle and resolution](#phase-10-work-order-lifecycle-and-resolution)
- [Phase 11: Integration and dashboards](#phase-11-integration-and-dashboards)
- [Phase 12: Testing, security and optimization](#phase-12-testing-security-and-optimization)
- [6. Incremental end-to-end testing](#6-incremental-end-to-end-testing)
- [7. Requirements coverage](#7-requirements-coverage)
- [8. Risks, dependencies and fallbacks](#8-risks-dependencies-and-fallbacks)
- [9. Future enhancements](#9-future-enhancements)
- [10. Implementation roadmap](#10-implementation-roadmap)
- [11. Unresolved decisions](#11-unresolved-decisions)

---

## 1. How to use this plan

- **Task IDs** such as `P5-T03` are permanent. New tasks take the next free number in their phase.
- **Work on one task at a time,** in the listed order. "Needs" names tasks that must be complete first. Every task also needs the previous phase checkpoint named in its prerequisites.
- **Checkpoints** (`CP-n`) end each phase. Do not start a dependent phase until its checkpoint passes.
- **[Proposed]** marks a suggestion that is not yet approved. `PC-nn` and `AD-nn` are open decisions in the source documents.
- Everything in Phases 1 to 12 is **MVP**, unless marked **Deferred** or **Future**.

**A task is done when:**

1. The code follows `CLAUDE.md`, with no duplicated logic.
2. Its tests are written and pass, together with the existing tests.
3. Errors, permissions and input validation are handled.
4. New environment variables are in `.env.example`, and affected documentation is updated.
5. The result is reported as completed, pending or blocked, with evidence.

Tick a checkbox only after all five are true.

---

## 2. Starting point

### 2.1 Repository

Inspected on 2026-12-16. The project contains only the three source documents. It is not a Git repository, and no component has been implemented.

### 2.2 Development computer

| Item | Found | Effect on the plan |
|---|---|---|
| Python | 3.13 and 3.11; uv installed | Use Python 3.11 with uv [Proposed] |
| Node.js | 22, npm 10 | Suitable for Vite |
| PostgreSQL | Version 18 running, **PostGIS not installed** | Enough for Phase 3, but not Phase 4 |
| Docker | Installed, not running | Not required by this plan |
| ffmpeg | Installed | Its `ffprobe` tool can check audio length |
| GPU | RTX 3050, 6 GB | Can run BGE-M3, the only AI model that runs locally |
| Free disk | About 29 GB | Enough, but check before installing PyTorch and downloading BGE-M3 |

### 2.3 Confirmed decisions

Confirmed by the project owner on 2026-12-16:

| Decision | Choice |
|---|---|
| AD-01 Background jobs | Job table in PostgreSQL |
| AD-02 Browser login | Secure, `HttpOnly`, `SameSite` cookie with CSRF protection |
| AD-03 ChromaDB | Server mode |
| AD-15 ORM and migrations | SQLAlchemy 2, GeoAlchemy2 and Alembic. The folder layout in Section 4.1 is still proposed |
| AD-16 Status updates | Polling |
| Frontend language | React + Vite with **JavaScript**, not TypeScript |
| Multimodal processing | **Sarvam API** for speech to text, document parsing, OCR and photo understanding. It replaces Whisper, Docling, PyMuPDF and Gemini Vision. This closes AD-05 (OCR engine) and AD-06 (PyMuPDF licence) |
| Deployment and container setup | **Deferred** |

Task P1-T02 records these in the source documents.

### 2.4 Sarvam API coverage

Checked against Sarvam's public documentation on 2026-12-16. Check again before starting Phase 5, because models, prices and limits can change.

| Input | Sarvam service | Documented limits |
|---|---|---|
| Voice | Speech to Text (`saaras:v4`), with automatic language detection | 22 Indian languages and English. Direct requests up to 30 seconds; batch jobs up to 2 hours per file |
| PDF, DOCX and scans | Document AI **Parse**, which includes OCR and returns Markdown and page-level JSON | 22 Indian languages and English. 20 pages per request; 100 MiB per file |
| Complaint photos | Sarvam's chat API with an **image-capable hosted model**, such as `gemma4` or `glm5.3-flash` | Model must be chosen by testing (U-05) |
| Typed text | None needed | Python normalization only |

**Why photos use a different Sarvam service:** Sarvam Vision is documented for reading documents. Its documentation does not describe understanding a scene, such as recognizing a pothole or an overflowing bin. Sarvam's own chat models accept text only, but the same API hosts other models that accept images. Everything still uses one provider and one API key.

**Cost:** new accounts receive ₹100 in credits. Listed pay-as-you-go prices are ₹0.49 per audio minute and ₹0.50 per parsed page, before GST.

---

## 3. Conflicts and gaps found

These were found while comparing the source documents. The plan uses the proposed handling unless you decide otherwise.

| ID | Issue | Proposed handling |
|---|---|---|
| C-01 | Login is in Phase 3, but the database is Phase 4 | Phase 3 creates only the tables it needs. Phase 4 adds the rest |
| C-02 | If details are still missing after a citizen replies, the requirements use T5, which starts from `NEEDS_INFO`. The reply has already changed the status to `PROCESSING` | Use T6, with the review reason "details still missing". Correct T5 and the trigger list |
| C-03 | Password recovery (FR-04) is MVP, but no email or SMS channel is approved (FR-47 is Future) | An Admin issues a single-use, short-lived reset code, delivered outside the system [PC-12, PC-13] |
| C-04 | FR-26 searches only open complaints for duplicates, but EC-12 says staff see earlier closed ones | Search both. Only open matches are duplicate candidates; closed matches are shown as information |
| C-05 | BR-13 recalculates priority when linked reports change, but does not cover a work order that already exists | Update the active work order's priority unless staff have overridden it, and audit the change. Needs confirmation |
| C-06 | Rate limiting and password reset need storage that is not in the architecture's table list | Add two small tables: `rate_limits` and `password_reset_tokens` |
| C-07 | Deployment is deferred, but HTTPS, backups and availability (NFR-01, NFR-16) can only be verified on a deployed system | Phase 12 produces a release candidate. It must not be called production ready |
| C-08 | The source documents name Whisper, Docling, PyMuPDF and Gemini Vision for input processing | Sarvam replaces them. P1-T02 updates the stack tables, Section 6 of the architecture and the processing column of FR-12 |
| C-09 | Sarvam's speech documentation lists no confidence value, but the architecture uses low transcription confidence as a quality signal | Use an empty or very short transcript compared with the audio length, and an unsupported language, as the signals |
| C-10 | Sarvam keeps Document AI files for 45 days by default, and other API data indefinitely until a retention period is set | Set "No retention" for Model APIs. Shorter Document AI retention needs an enterprise agreement. Include both in the privacy decision [PC-16] |

---

## 4. Shared foundations

### 4.1 Repository layout [Proposed]

```text
CIVICFLOW-AI/
├── backend/
│   ├── app/
│   │   ├── main.py            API entry point
│   │   ├── worker.py          Background worker entry point
│   │   ├── core/              Settings, logging, errors, security
│   │   ├── db/                Engine, sessions, SQLAlchemy models
│   │   ├── schemas/           Pydantic request and response models
│   │   ├── api/               Dependencies and routes
│   │   ├── services/          Business rules
│   │   ├── repositories/      Database queries
│   │   ├── processing/        Sarvam client and unified complaint input
│   │   ├── support/           rag/, gis/, hitl/, files/
│   │   ├── llm/               Model interface for the five agents
│   │   ├── agents/            One folder for each of the five agents
│   │   ├── workflow/          State, routing, graph, checkpoints
│   │   └── jobs/              Queue and job handlers
│   ├── migrations/            Alembic
│   ├── scripts/               Admin creation, sample data, imports
│   └── tests/                 unit/, integration/, evaluation/
├── frontend/
│   └── src/                   api/, auth/, components/ (ui/ common/ layout/), features/, hooks/, lib/, pages/, routes/, test/, utils/
├── sample-data/               Clearly labelled fictional data
├── docs/
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

### 4.2 Technical conventions

| Topic | Convention |
|---|---|
| Database access | Synchronous SQLAlchemy sessions. psycopg's async mode does not work with the default Windows event loop, and synchronous code is simpler. FastAPI runs these endpoints in its thread pool |
| Transactions | A service owns the transaction. Status, audit entry, timeline entry and job are saved together |
| Dependencies | Exact versions in `uv.lock` and `package-lock.json`. Check licence and Python support before adding any library |
| External services | Accessed through an interface, with a fake version for automated tests |
| Sample values | Labelled `SAMPLE` in data and configuration. Startup in production mode fails if sample scoring weights are active (BR-16) |
| Times | Stored in UTC |

### 4.3 Configuration and `.env.example`

Settings are validated at startup. A missing required value stops the application with a clear message. Scoring weights and review thresholds are stored in `config_versions`, not in environment variables.

| Group | Variables | Added in |
|---|---|---|
| Application | `APP_ENV`, `LOG_LEVEL`, `ALLOWED_ORIGINS` | P1 |
| Database | `DATABASE_URL`, `TEST_DATABASE_URL` | P3 |
| Authentication | `JWT_SECRET`, `JWT_EXPIRY_MINUTES`, `COOKIE_SECURE` | P3 |
| Files | `FILE_STORAGE_BACKEND`, `FILE_STORAGE_PATH`, upload limits | P5 |
| Worker | `WORKER_POLL_SECONDS`, `JOB_MAX_ATTEMPTS`, `JOB_LOCK_SECONDS` | P5 |
| Input processing | `SARVAM_API_KEY`, `SARVAM_STT_MODEL`, `SARVAM_VISION_MODEL`, `SARVAM_TIMEOUT_SECONDS` | P5 |
| Agent models | `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, provider and model for each agent | P8 |
| GIS | `GEOCODER_PROVIDER`, `GEOCODER_URL`, `GEOCODER_API_KEY`, `VITE_MAP_TILE_URL`, `VITE_MAP_ATTRIBUTION` | P6 |
| RAG | `CHROMA_URL`, `EMBEDDING_MODEL`, `EMBEDDING_DEVICE` | P7 |

Anything starting with `VITE_` is visible in the browser and must never contain a secret.

### 4.4 Database schema by migration

| Migration | Phase | Tables |
|---|---|---|
| M01 identity | 3 | `departments`, `users`, `audit_logs`, `rate_limits`, `password_reset_tokens` |
| M02 reference | 4 | PostGIS extension, `categories`, `department_responsibilities`, `administrative_areas`, `config_versions` |
| M03 complaints | 4 | `complaints`, `complaint_files`, `file_extractions`, `complaint_events`, `information_requests`, `duplicate_candidates`, `feedback`, `notifications`, `jobs` |
| M04 knowledge | 4 | `policy_documents`, `policy_versions`, `policy_chunks` |
| M05 workflow | 4 | `workflow_runs`, `agent_runs`, `review_tasks`, `priority_assessments` |
| M06 work orders | 4 | `work_orders`, `work_order_notes`, `work_order_citations`, and the work order link on `complaint_files` |
| Checkpoints | 9 | Created by the LangGraph library in a separate schema |

`sensitive_places` is added only if PC-05 includes location sensitivity and data is supplied. Columns and constraints follow Section 12 of `SYSTEM_ARCHITECTURE.md`.

### 4.5 API contracts by phase

All paths start with `/api/v1`. Errors use one format: `code`, `message`, `fields`, `request_id`.

| Phase | Endpoint | Input | Result |
|---|---|---|---|
| 3 | `POST /auth/register`, `/login`, `/logout`; `GET /auth/me` | Credentials | Login cookie, current user |
| 3 | `POST /auth/password-reset` | Reset code, new password | 204 |
| 3 | `GET, POST, PATCH /admin/users`; `POST /admin/users/{id}/reset-code` | User details | User, single-use code |
| 4 | `GET /categories`; `GET, POST, PATCH /admin/categories`, `/admin/departments` | Reference data | Records |
| 4 | `GET, POST /admin/config` | New configuration version | Active version |
| 5 | `POST /complaints` (multipart, `Idempotency-Key` header) | Text, files, location, suggested category | 201: ID, reference number, status |
| 5 | `GET /complaints`, `/complaints/{id}`, `/complaints/{id}/timeline` | Filters, page | Records within the user's scope |
| 5 | `POST /complaints/{id}/withdraw`; `GET /files/{id}` | None | Status; file |
| 6 | `GET /geo/search`, `/geo/reverse` | Address or coordinates | Candidate locations |
| 7 | `GET, POST /admin/policies`; `POST /admin/policies/{id}/versions`; `PATCH .../versions/{id}` | Document, active flag | Indexing status |
| 9 | `GET /reviews`, `/reviews/{id}`; `POST /reviews/{id}/decision` | Decision, edits, reason | 202 |
| 9 | `POST /complaints/{id}/information-reply` | Text, files | 202 |
| 10 | `GET /work-orders`, `/work-orders/{id}`; `POST .../start`, `/notes`, `/complete`, `/return` | Note, photo, reason | Updated work order |
| 10 | `POST /complaints/{id}/close`, `/reopen`, `/feedback` | Rating, reason | Updated complaint |
| 11 | `GET /analytics/summary`, `/analytics/trends`, `/analytics/ai-oversight`; `GET /geo/complaints` | Dates, filters | Totals, GeoJSON |
| 11 | `GET /notifications`; `POST /notifications/{id}/read`; `GET /admin/audit` | Filters | Records |

### 4.6 Data flow between modules

| From | To | What is passed |
|---|---|---|
| Submission API | Worker | Job containing the complaint ID only |
| File service | Processing | File reference and verified type |
| Processing | Workflow | Unified complaint input |
| GIS service | Verification, Prioritization and Department Agents | Areas, distances, nearby complaints |
| RAG service | Department and Resolution Agents | Text with citation IDs, or "none found" |
| Agents | Workflow state | One validated output section per agent |
| Workflow | Review service | Review reason and step |
| Review service | Worker | Resume job containing the saved decision ID |
| Workflow | Work order service | Validated draft and run ID |
| Services | Dashboard | Stored records, through the analytics API |

---

## 5. Phase order and milestones

```mermaid
flowchart LR
    P1["1 Setup"] --> P2["2 Frontend"]
    P1 --> P3["3 Backend + auth"]
    P3 --> P4["4 Database"]
    P2 --> P5["5 Ingestion"]
    P4 --> P5
    P5 --> P6["6 GIS"]
    P5 --> P7["7 RAG"]
    P6 --> P8["8 Agents"]
    P7 --> P8
    P8 --> P9["9 HITL"]
    P9 --> P10["10 Work orders"]
    P10 --> P11["11 Dashboards"]
    P11 --> P12["12 Hardening"]
```

Phases 2 and 3, and Phases 6 and 7, do not depend on each other. Either may be done first.

| Milestone | After | What can be demonstrated |
|---|---|---|
| **M1 Foundation** | Phase 4 | All four roles can log in, with permissions enforced and the full schema in place |
| **M2 Intake** | Phase 6 | A citizen submits text, files and a location; content is extracted and the jurisdiction found |
| **M3 Intelligence** | Phase 8 | Five agents turn a test complaint into a grounded work order draft |
| **M4 Working end-to-end MVP** | Phase 10 | A complaint goes from submission through staff review and department work to closure, in the browser |
| **M5 Complete MVP** | Phase 11 | Dashboards, map, administration and notifications are finished |
| **M6 Release candidate** | Phase 12 | All acceptance criteria pass; deployment is still deferred |

---

## Phase 1: Repository and project setup

**Objective:** create a clean, repeatable base for development.
**Expected outcome:** a new developer can install both projects and run all checks from documented commands.

**Prerequisites:** approval of this plan and the layout in Section 4.1.

**Technologies and libraries:** Git, uv, Python 3.11, npm. [Proposed] pytest, Ruff and mypy for the backend; ESLint, Prettier, Vitest and React Testing Library for the frontend.

### Tasks

- [x] **P1-T01** Initialize Git with a `main` branch and `.gitignore` covering `.env`, uploads, model caches, virtual environments, `node_modules` and build output. Needs: none
- [x] **P1-T02** Record the decisions in Section 2.3, including Sarvam and JavaScript, and the approved handling of Section 3 in the three source documents. Needs: none. Done for Sarvam, JavaScript and the approved AD items. The lifecycle corrections C-02 and C-05 are deliberately left for the Phase 9 decision
- [ ] **P1-T03** Choose and add a project `LICENSE`. The project owner decides. Needs: none
- [x] **P1-T04** Create the backend project with pinned Python, `uv.lock` and an empty `app` package. Needs: P1-T01
- [x] **P1-T05** Configure formatting, linting, type checking and tests for the backend, with one passing sample test. Needs: P1-T04
- [x] **P1-T06** Create `.env.example` and the typed settings module, with validation at startup. Needs: P1-T04
- [x] **P1-T07** Write `README.md` with verified setup steps for Windows, and note the disk space needed for BGE-M3. Needs: P1-T05, P1-T06
- [x] **P1-T08** Add the verified commands to `CLAUDE.md` and update its project status. Needs: P1-T07

### Files and modules

`.gitignore`, `.env.example`, `LICENSE`, `README.md`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/app/core/config.py`, `backend/tests/`. Updates to the three source documents.

### Integration requirements

- **API and database:** none.
- **Modules:** every later backend module reads settings from `core/config.py`, never directly from the environment.

### Testing and validation

- Settings fail clearly when a required value is missing.
- Lint, type check and tests pass on a fresh copy of the repository.
- Git does not track `.env` or any secret.

### Completion criteria and deliverables

**Deliverables:** repository, backend project, settings module, setup guide.
**Checkpoint CP-1:** the documented commands work in a fresh folder, and the folder layout and tools are approved.

---

## Phase 2: Frontend initialization

**Objective:** build the application shell that every portal will use.
**Expected outcome:** a responsive React application with routing, shared components and an API client, ready to connect to the backend.

**Prerequisites:** CP-1.

**Technologies and libraries:** React and Vite with JavaScript (`.jsx`), Tailwind CSS, shadcn/ui (added at the owner's request), React Router, Axios. React Leaflet is added in Phase 5 and Recharts in Phase 11, when first used.

### Tasks

- [x] **P2-T01** Create the Vite project from its React JavaScript template, with Tailwind CSS, linting and tests. Needs: P1-T01
- [x] **P2-T02** Configure the development proxy from `/api` to the backend, so that cookies work on one origin. Needs: P2-T01
- [x] **P2-T03** Define colors, spacing and typography, with contrast that meets WCAG 2.1 AA. Needs: P2-T01
- [x] **P2-T04** Build shared components: button, input, select, table, pagination, dialog, status badge, alert, and loading, empty and error states. Needs: P2-T03
- [x] **P2-T05** Create the Axios client with cookies, CSRF header, error conversion and handling of expired sessions. Needs: P2-T02
- [x] **P2-T06** Create routes and layouts for the public area and four portals, loaded on demand. Needs: P2-T04
- [x] **P2-T07** Create the authentication context and role-aware route guards, tested with a fake user. Needs: P2-T05, P2-T06
- [x] **P2-T08** Build the login, registration and password reset pages against the contracts in Section 4.5. Needs: P2-T07

### Files and modules

`frontend/vite.config.js`, `frontend/src/main.jsx`, `frontend/src/api/client.js`, `frontend/src/auth/`, `frontend/src/components/`, `frontend/src/routes/`, `frontend/src/pages/auth/`.

### Integration requirements

- **API:** contracts for `/auth/*`. Responses are simulated until Phase 3.
- **Database:** none.
- **Modules:** pages call API modules only, never Axios directly. Route guards are for convenience; the server enforces access.

### Testing and validation

- Component tests for shared controls, keyboard use and error states.
- Route guard tests for each of the four roles and for signed-out users.
- Layout check at 360 px, tablet and desktop widths (NFR-17).

### Completion criteria and deliverables

**Deliverables:** application shell, shared components, API client, authentication pages.
**Checkpoint CP-2:** the production build succeeds, tests pass, and each simulated role sees only its own portal.

**Phase 2 notes (2026-12-16):** the pages were tested with simulated responses and a fake signed-in user, and have not run against a real backend. (Update: confirmed in Phase 3. The real backend matched all four assumptions below, and the pages were checked against it in a browser.) Task P3-T07 must match four assumptions the frontend makes: the CSRF cookie `csrf_token` and header `X-CSRF-Token`; the role values `citizen`, `staff`, `officer`, `admin`; `/auth/me` returning `{ id, email, role, department_id }`; and the reset request body `{ code, new_password }`. Task P2-T04 used shadcn/ui components, with shared wrappers in `frontend/src/components/common/`. Task P2-T08 asks for a confirm-password field on the register page, which the contract does not need but the frontend adds. A true 360 px visual check was not possible with headless Chrome; the layout uses standard responsive classes and is covered by the layout tests only indirectly, so check it in a browser (device mode).

---

## Phase 3: Backend, authentication and RBAC

**Objective:** build the API foundation and secure access control.
**Expected outcome:** users of all four roles can log in, and every protected endpoint enforces its permissions.

**Prerequisites:** CP-1, a PostgreSQL database (the existing version 18 is sufficient), approval of the permission matrix [PC-19], and a decision on password recovery [PC-12, C-03]. P3-T11 also needs CP-2.

**Technologies and libraries:** FastAPI, Uvicorn, Pydantic, SQLAlchemy 2, Alembic, psycopg 3. [Proposed] PyJWT for tokens and argon2-cffi for password hashing.

### Tasks

- [x] **P3-T01** Create the FastAPI application with version prefix, health endpoint and allowed origins. Needs: P1-T06
- [x] **P3-T02** Add structured logging with a request ID, and masking of sensitive fields. Needs: P3-T01
- [x] **P3-T03** Add the shared error format and handlers for validation, permission, not found, conflict and unexpected errors. Needs: P3-T02
- [x] **P3-T04** Set up database sessions, the model base and Alembic, with a separate test database. Needs: P3-T01
- [x] **P3-T05** Create migration M01, including a token version on `users` and the rule that only officers have a department. Needs: P3-T04
- [x] **P3-T06** Build the audit service, which writes entries in the caller's transaction. The application database account cannot update or delete them. Needs: P3-T05
- [x] **P3-T07** Build registration, login, logout and current user, with password hashing, login cookie and CSRF check. Needs: P3-T03, P3-T06
- [x] **P3-T08** Build permission and scope dependencies from one central definition of the role matrix, denying by default. Needs: P3-T07
- [x] **P3-T09** Build Admin user management, protecting the last active Admin. Deactivation, role change and password change take effect at once. Needs: P3-T08
- [x] **P3-T10** Add rate limiting for login and registration, the password reset code flow, and a script that creates the first Admin. Needs: P3-T09
- [x] **P3-T11** Connect the frontend authentication pages and route guards to the real API. Needs: P3-T10, P2-T08
- [x] **P3-T12** Write `docs/api.md` and `docs/security.md` for the implemented features. Needs: P3-T11

### Files and modules

`backend/app/main.py`, `core/logging.py`, `core/errors.py`, `core/security.py`, `db/session.py`, `db/models/identity.py`, `api/deps.py`, `api/routes/auth.py`, `api/routes/admin_users.py`, `services/identity.py`, `services/audit.py`, `migrations/`, `scripts/create_admin.py`.

### Integration requirements

- **API:** `/health`, `/auth/*`, `/admin/users`.
- **Database:** migration M01.
- **Modules:** all later routes use the dependencies from P3-T08. All later services use the audit service from P3-T06.

### Testing and validation

- Valid, expired, altered and missing tokens; missing CSRF token; deactivated user with an unexpired token.
- Every role against every endpoint, including denied access.
- Passwords, tokens and reset codes never appear in logs.
- Attempts to update or delete audit entries fail.
- Migrations run forwards and backwards on an empty database.

### Completion criteria and deliverables

**Deliverables:** running API, authentication, RBAC, audit service, user management.
**Checkpoint CP-3:** all four roles can log in through the browser, and every permission test passes.

**Phase 3 notes (2026-12-16):**
- Permission matrix (PC-19) and Admin-issued reset codes (PC-12, C-03) were accepted as proposed, for development.
- `users.password_hash` is **nullable**. An Admin creates an account with no password and receives a one-time code; the person sets their own password with it. This keeps Admins from ever knowing a password.
- Database tests run in a transaction that is rolled back, and need `TEST_DATABASE_URL`. They were verified against a temporary PostgreSQL 18 cluster, not the owner's own database. The owner still needs to create the `civicflow` and `civicflow_test` databases (README, "Create the databases").
- The API starts with `uvicorn app.main:create_app --factory`.
- Verified in a real browser (headless Chrome, 19 checks): sign in, wrong password, role-based redirects, no-access page, reload keeps the session, register, duplicate email, sign out.
- Not done: file uploads, the departments admin screens (Phase 4), `/admin/audit` (Phase 11), cleaning up old `rate_limits` rows, and trusted proxy headers (deployment).

---

## Phase 4: Database design and migrations

**Objective:** create the complete MVP schema with its integrity rules.
**Expected outcome:** one command builds the database and loads clearly labelled sample data.

**Prerequisites:** CP-3, and **a PostgreSQL database with PostGIS, reachable through `DATABASE_URL`**. How PostGIS is provided is still open (U-01). This phase cannot start until it is available.

**Technologies and libraries:** PostgreSQL, PostGIS, SQLAlchemy 2, GeoAlchemy2, Alembic.

### Tasks

- [x] **P4-T01** Confirm the PostGIS connection, versions and permissions for both development and test databases. Needs: P3-T04
- [x] **P4-T02** Create migration M02: PostGIS, categories, responsibilities, areas with boundaries, and configuration versions. Needs: P4-T01, P3-T05
- [x] **P4-T03** Create migration M03: complaints, files, extractions, timeline, information requests, duplicates, feedback, notifications and jobs. Needs: P4-T02
- [x] **P4-T04** Create migration M04: policy documents, versions and chunks. Needs: P4-T02
- [x] **P4-T05** Create migration M05: workflow runs, agent runs, review tasks and priority assessments. Needs: P4-T03
- [x] **P4-T06** Create migration M06: work orders, notes and citations, including the single active work order rule. Needs: P4-T04, P4-T05
- [x] **P4-T07** Add B-tree indexes for the main filters and GiST indexes for spatial columns. Needs: P4-T06
- [x] **P4-T08** Build the repository layer with scope filters (own, department, all) and pagination. Needs: P4-T06, P3-T08
- [x] **P4-T09** Build the configuration service: versioned values, validation, audit entry and active version lookup. Needs: P4-T08
- [x] **P4-T10** Build the Admin APIs for categories, departments and responsibilities. Items in use are deactivated, not deleted (EC-15). Needs: P4-T08
- [x] **P4-T11** Create fictional sample data: areas, departments, categories, users and scoring values, all labelled `SAMPLE`. Needs: P4-T09, P4-T10
- [x] **P4-T12** Write `docs/database-schema.md`. Needs: P4-T07

### Files and modules

`backend/app/db/models/` (one file per table group), `backend/migrations/versions/`, `repositories/`, `services/configuration.py`, `api/routes/admin_reference.py`, `api/routes/admin_config.py`, `scripts/seed_sample_data.py`, `sample-data/`.

### Integration requirements

- **API:** `/categories`, `/admin/categories`, `/admin/departments`, `/admin/config`.
- **Database:** migrations M02 to M06.
- **Modules:** repositories are the only code that queries tables. The configuration service supplies weights, thresholds and limits to every later module.

### Testing and validation

- Each constraint rejects invalid data: a second active work order, a repeated idempotency key, self-duplicates, and an officer without a department.
- Migrations run from empty to latest and back.
- Scope filters never return another citizen's or department's records.
- Spatial columns store SRID 4326 with longitude first.
- Loading sample data twice creates no duplicates.

### Completion criteria and deliverables

**Deliverables:** complete schema, repositories, configuration service, sample data.
**Checkpoint CP-4 (M1 Foundation):** the database can be rebuilt from nothing, constraints are proven by tests, and the schema is approved before complaint features begin.

**Phase 4 notes (2026-12-16):**
- PostGIS 3.7 is installed in the owner's PostgreSQL 18 (Stack Builder). The owner's databases `civicflow` and `civicflow_test` were created with `scripts/windows/setup-database.ps1` (run as administrator, which also reset the lost `postgres` password). The full suite (721 tests) passes on the owner's own test database, and the migrations are applied to `civicflow` (revision 0006).
- 28 tables in migrations M02 to M06 (generated from the models, then split and checked: the test suite compares the models against the migrated database, and runs the migrations down and up).
- Added beyond the architecture's table list (see `docs/database-schema.md`): nullable `users.password_hash`, `rate_limits`, `password_reset_tokens`, `dedupe_key` columns, `complaint_events.visibility`, `duplicate_candidates.candidate_is_open`, `priority_assessments.is_current`, `config_versions.is_sample`. `sensitive_places` was not created, as planned (PC-05).
- The scoped repositories cover complaints, files, timelines, work orders and notifications. The API routes that use them come with their features (Phases 5, 9 and 10).
- Configuration kinds are `scoring`, `review` and `duplicates`. Their shapes are proposals; the real factors, weights and thresholds are still PC-05, PC-08 and PC-09.
- The app now refuses to start in production without confirmed (non-sample) scoring values.
- PostGIS promotes a single polygon to a multipolygon on insert (observed in 3.7), so the boundary column always holds one type.
- The test setup no longer drops the whole schema, which would remove PostGIS. It removes only what the app created.
- **Not done:** `CP-4` asks for owner approval of the schema before complaint features begin. That review is still to do. The first Admin account has not been created yet (it asks for a password, so the owner runs it).

---

## Phase 5: Multimodal complaint ingestion

**Objective:** accept complaints safely and convert every input type to one structure.
**Expected outcome:** a citizen submits a complaint in the browser, gets a reference number at once, and the worker produces a unified complaint input.

**Prerequisites:** CP-2, CP-4, a Sarvam API key with credits, and decisions on file limits [PC-14] and languages [PC-15]. **Use only fictional test content until PC-16 is resolved.**

**Technologies and libraries:** Sarvam API (Speech to Text, Document AI Parse, and a hosted image-capable model), python-multipart, React Leaflet. OpenCV stays only to prepare photos before sending; it makes no judgments about content. [Proposed] Sarvam's Python SDK, and a lightweight library to detect file types.

**Processing design**

| Input | Local step | Sarvam step | Result |
|---|---|---|---|
| Text | Normalize | None | Clean text |
| Photo | Remove location metadata, resize, convert WebP to JPEG | Image-capable model with a fixed JSON schema | Issue seen, visible text, hazards, quality flags |
| Voice | Check length | Speech to Text batch job, in the spoken language | Transcript and language |
| PDF, DOCX | Check file safety and page limit | Document AI Parse job | Markdown text by page |

All four results go into the same unified complaint input. The rest of the system does not know that Sarvam was used.

### Tasks

**Submission**

- [x] **P5-T01** Build the file service: storage interface, local private storage, generated names, checksums and deletion. Needs: P4-T08
- [x] **P5-T02** Add file validation: real content type, extension, size, count, macro-enabled DOCX and decompressed size. Needs: P5-T01
- [x] **P5-T03** Build the lifecycle service with transitions T1 to T20 as one table. Each change locks the record, checks the role, and writes audit and timeline entries. Needs: P4-T08, P3-T06
- [x] **P5-T04** Build the job queue: add, claim with row locking, retry with delay, recover stuck jobs and mark failures. Needs: P4-T08
- [x] **P5-T05** Build the submission API: idempotency, files, complaint, audit entry and job. Remove stored files if the transaction fails. Needs: P5-T02, P5-T03, P5-T04
- [x] **P5-T06** Build complaint list, detail, timeline, withdrawal and authorized file download. Needs: P5-T05

**Processing**

- [x] **P5-T07** Build the worker with clean shutdown, request ID logging and orphaned file removal. Needs: P5-T04
- [x] **P5-T08** Define the unified complaint input schema and text normalization. Needs: P5-T07
- [x] **P5-T09** Build one Sarvam client with timeouts, retries, batch job polling, usage recording and a fake version for tests. Handle rate limits (429), exhausted credits (402) and overload (503) separately. Needs: P5-T07
- [x] **P5-T10** Build photo processing. First compare image-capable Sarvam models on sample photos of every category, and record the choice (U-05). Then prepare the photo and request structured findings. Needs: P5-T08, P5-T09
- [x] **P5-T11** Build voice processing with Sarvam Speech to Text. Flag empty or unusually short transcripts (C-09). Needs: P5-T08, P5-T09
- [x] **P5-T12** Build PDF, DOCX and scan processing with Sarvam Document AI Parse, within its 20-page limit. Needs: P5-T08, P5-T09
- [x] **P5-T13** Combine the results. One failed file does not stop the rest; complete failure leads to staff review. Needs: P5-T10, P5-T11, P5-T12

**Interface and documentation**

- [x] **P5-T14** Build the complaint form with text, file upload, map pin, device location and field-level errors. Needs: P5-T05, P3-T11
- [x] **P5-T15** Build the citizen's complaint list, detail page, timeline and polling. Needs: P5-T06, P5-T14
- [x] **P5-T16** Write `docs/multimodal-processing.md` and update `docs/api.md`. Needs: P5-T13

### Files and modules

`support/files/`, `services/complaint.py`, `services/lifecycle.py`, `jobs/queue.py`, `jobs/handlers.py`, `worker.py`, `processing/sarvam_client.py`, `processing/pipeline.py`, `processing/schemas.py`, `api/routes/complaints.py`, `api/routes/files.py`, `frontend/src/features/complaints/`, `frontend/src/components/map/`.

### Integration requirements

- **API:** `/complaints`, `/complaints/{id}/timeline`, `/complaints/{id}/withdraw`, `/files/{id}`.
- **Database:** writes complaints, files, extractions, events and jobs.
- **Modules:** the worker passes only IDs between steps. Complaints stay in `PROCESSING` after extraction until the workflow is connected in Phase 9.

### Testing and validation

- Files: corrupt, oversized, disguised, encrypted, silent, blurred and empty (EC-01 to EC-04).
- The same request sent twice creates one complaint. A database failure leaves no file or record behind (EC-26).
- All transitions succeed for allowed roles, and every other combination is refused.
- Two workers never process the same job, and a stopped worker's job is recovered.
- Sarvam timeout, rate limit, exhausted credits and failed batch jobs never lose a complaint.
- Photos sent to Sarvam contain no location metadata, and no request contains account details.
- One real Sarvam test for each input type, including at least one regional language, kept separate from the standard test run.

### Completion criteria and deliverables

**Deliverables:** submission form, file service, worker, lifecycle service, Sarvam processing for every input type.
**Checkpoint CP-5:** a complaint with text, image, audio, PDF and DOCX produces a valid unified input, and submission still works while the worker is stopped (E2E-1).

**Phase 5 notes (2026-12-16):**
- Decisions: PC-14 limits accepted as proposed; PC-15 speech languages Tamil, English, Hindi, Malayalam, Telugu; photo model U-05 `glm5.3-flash` (comparison in `docs/multimodal-processing.md`, with its small-sample caveat).
- Verified in a real browser with the real worker and Sarvam (11 checks): a complaint with a photo, a Tamil recording and a scanned Hindi PDF was submitted, processed and shown with live status. Also verified by 12 real-service tests (5 languages, the long-clip batch route, 4 document types, a prompt-injection photo, a real pothole photo).
- Bugs found by testing: MP3 length reading failed on MPEG-2 audio (Sarvam's own speech output), blank `TEST_DATABASE_URL=`/`SARVAM_API_KEY=` in `.env` were treated as values, and stale form errors stayed on screen.
- The `create_admin` script crashed after creating the account (reading an object after its session closed); fixed and now tested.
- The owner asked for fewer tests: Phase 5 added about 35 backend and 9 frontend tests focused on real risks.
- Not done: address search and jurisdiction (Phase 6), the agents (Phase 8), `C-02`/`C-05` still open for Phase 9. Notifications for status changes arrive in Phase 11.
- Documented limit: malware scanning (AD-14) and PDF active-content detection in compressed streams.

---

## Phase 6: GIS and jurisdiction lookup

**Objective:** give every complaint a trusted location and jurisdiction.
**Expected outcome:** citizens can find an address, and the system identifies the area and nearby complaints.

**Prerequisites:** CP-5, a geocoding and tile provider for development [AD-07], and boundary data [PC-03]. Fictional boundaries are used until official data arrives.

**Technologies and libraries:** PostGIS, GeoAlchemy2, React Leaflet, OpenStreetMap, GeoJSON. [Proposed] HTTPX for geocoding requests.

### Tasks

- [x] **P6-T01** Create the boundary import script: GeoJSON input, SRID 4326, and checks for invalid or overlapping shapes. Needs: P4-T11
- [x] **P6-T02** Build jurisdiction lookup returning found, outside, or unclear. Unclear covers several matches and a GPS accuracy radius that crosses a boundary. Needs: P6-T01
- [x] **P6-T03** Build nearby complaint search in meters, with category and time filters. Return open and closed matches separately (C-04). Needs: P6-T02
- [x] **P6-T04** Build the geocoding interface with timeout, rate limit, identification header and caching where permitted. Provide a fake version for tests. Needs: P3-T10
- [x] **P6-T05** Build the address search and reverse lookup APIs. Needs: P6-T04
- [x] **P6-T06** Add address search and final pin confirmation to the complaint form. Record the location source and accuracy. Needs: P6-T05, P5-T14
- [x] **P6-T07** Warn the citizen when a pin is outside the boundary, without blocking submission (EC-08). Needs: P6-T02, P6-T06
- [x] **P6-T08** Save the jurisdiction during complaint processing. Needs: P6-T02, P5-T13
- [x] **P6-T09** Write `docs/gis.md`, including provider terms and attribution. Needs: P6-T08

**Re-verified 2026-12-16.** Fixed: a typed address placed a pin at the default centre; decimal coordinates could not be typed; a looked-up address stayed after the pin moved; a previous pin's boundary answer showed while the new one loaded; boundary edges were curved; rejected and duplicate complaints counted as duplicate candidates; same-named areas confused the import. Open limit: the geocoder rate limit is per server process, and signed-in users are not limited individually.

### Files and modules

`support/gis/` (`geocoder`, `jurisdiction`, `nearby`), `repositories/spatial.py`, `api/routes/geo.py`, `scripts/import_boundaries.py`, `frontend/src/components/map/`, `frontend/src/utils/coordinates`.

### Integration requirements

- **API:** `/geo/search`, `/geo/reverse`.
- **Database:** `administrative_areas`, and location columns on `complaints`.
- **Modules:** jurisdiction and nearby search become tools for the Verification, Prioritization and Department Agents.

### Testing and validation

- Points inside, outside, exactly on an edge, and in overlapping areas.
- Distances checked against known values. Swapped latitude and longitude is caught.
- Geocoder timeout, no result and several results (EC-10). Location permission denied (EC-11).
- Only address text or coordinates are sent to the provider.
- Spatial queries use the GiST indexes.

### Completion criteria and deliverables

**Deliverables:** geocoding, jurisdiction lookup, nearby search, complete location picker.
**Checkpoint CP-6 (M2 Intake):** test locations return the correct area, and a complaint can still be submitted by map pin when the geocoder is unavailable.

---

## Phase 7: Municipal RAG knowledge base

**Objective:** provide approved municipal knowledge with reliable citations.
**Expected outcome:** Admins can publish a document, and hybrid search returns relevant, citable passages or clearly reports that none exist.

**Prerequisites:** CP-5, ChromaDB server available, enough disk space for BGE-M3, policy documents [PC-04], and the BM25 library and tokenizer [AD-04, PC-15]. Fictional documents are used until real ones are approved.

**Technologies and libraries:** LangChain, BGE-M3, ChromaDB, BM25, and Sarvam Document AI Parse for text extraction. [Proposed] sentence-transformers to run BGE-M3, rank-bm25 for BM25, and pypdf to split long PDFs.

### Tasks

- [x] **P7-T01** Build policy upload, versions and status, reusing the file service. New versions start inactive. Needs: P5-T02, P4-T10
- [x] **P7-T02** Build the indexing job and extraction, reusing the Sarvam document processing from Phase 5. Split PDFs longer than 20 pages and keep the original page numbers for citations. Needs: P7-T01, P5-T12
- [x] **P7-T03** Build structure-based chunking with headings, section and page. Keep tables whole where possible. Needs: P7-T02
- [x] **P7-T04** Build the BGE-M3 embedding service, recording the model version. Needs: P5-T07
- [x] **P7-T05** Store vectors in ChromaDB using cosine distance and the PostgreSQL chunk IDs. Needs: P7-T03, P7-T04
- [x] **P7-T06** Build BM25 search from active chunks, rebuilt when the active set changes. Needs: P7-T03
- [x] **P7-T07** Activate a version only after complete indexing, and replace the old version in one transaction. Needs: P7-T05, P7-T06
- [x] **P7-T08** Build RRF as a separate function, with a constant of 60 and fixed handling of ties. Needs: P7-T06
- [x] **P7-T09** Build the retrieval service: both searches, fusion, active version check, relevance check and citations. Report "none found" and "search failed" differently. Needs: P7-T07, P7-T08
- [x] **P7-T10** Build the Admin policy page and the citation source view. Needs: P7-T07, P3-T11
- [x] **P7-T11** Create a labelled question set and report Recall@5 for BM25, vector and hybrid search. Needs: P7-T09
- [x] **P7-T12** Add a command that rebuilds ChromaDB from PostgreSQL, and write `docs/rag.md`. Needs: P7-T09

**Re-verified 2026-12-16.** Fixed: citations named the first page of each 20-page batch; keyword search split Indian-language words and found nothing in a small collection; the threshold settings were ignored; the embedding model reloaded on every search; partly read documents were indexed; rebuilding with `--active-only` broke later activation; an active policy could not be withdrawn. P7-T11 and CP-7 were completed the same day with the real BGE-M3 model (`docs/rag.md`). LangChain (listed for this phase) is not used, as chunking and fusion are written directly.

### Files and modules

`support/rag/` (`ingestion`, `chunking`, `embeddings`, `vector_store`, `bm25`, `fusion`, `retriever`), `api/routes/admin_policies.py`, `scripts/rebuild_vector_index.py`, `tests/evaluation/retrieval/`, `frontend/src/features/policies/`.

### Integration requirements

- **API:** `/admin/policies` and its versions.
- **Database:** policy tables. ChromaDB holds only vectors and filter metadata.
- **Modules:** the retrieval service becomes a tool for the Department and Resolution Agents only. Complaints are never indexed.

### Testing and validation

- RRF results match hand-calculated rankings, including items found by only one search (AC-09).
- Inactive and partly indexed documents never appear.
- An unrelated question returns "none found" (EC-16). A stopped ChromaDB server returns an error, not "none found".
- Every citation leads to the correct document, version, and section or page.
- A rebuilt index returns the same results.

### Completion criteria and deliverables

**Deliverables:** policy management, hybrid retrieval, citations, retrieval report.
**Checkpoint CP-7:** the three-way retrieval comparison is recorded, and the relevance threshold is based on its results.

---

## Phase 8: Shared state and five agents

**Objective:** build the five agents and run them in sequence through shared state.
**Expected outcome:** a test complaint becomes a validated work order draft, with every AI statement checked.

**Prerequisites:** CP-6, CP-7, an LLM for each agent [AD-09], and sample scoring configuration. Official scoring values [PC-05] are not needed for development.

**Technologies and libraries:** LangGraph, LangChain model integrations, Gemini and/or Claude, Pydantic.

### Tasks

**Common parts**

- [x] **P8-T01** Define the typed shared state, with one owner for each section and no file content. Needs: P5-T08
- [x] **P8-T02** Build the effective value function: a staff decision takes precedence over agent output, and both are kept. Needs: P8-T01
- [x] **P8-T03** Build the model interface for Gemini and Claude, with a fake version, and the common agent structure: bounded context, masked phone numbers and emails, separated untrusted content, structured output, validation, up to 2 retries, and an `agent_runs` record. Needs: P8-T01, P5-T09
- [ ] **P8-T04** Choose the model for each agent by comparing candidates on a small labelled set, and record the decision. Needs: P8-T03

**Agents**

- [x] **P8-T05** Build the **Complaint Agent**: category, summary, details, hazard indicators, location clues and confidence. Needs: P8-T03
- [x] **P8-T06** Build the **Verification Agent**: missing details, contradictions, location result, possible duplicates and a specific citizen question. Needs: P8-T05, P6-T03
- [x] **P8-T07** Build the scoring service: rating conversion, weighted score, level, missing factor handling and stored details. Needs: P4-T09
- [x] **P8-T08** Build the **Prioritization Agent**: rated factors with reasons, then the Python score. Needs: P8-T06, P8-T07
- [x] **P8-T09** Build the **Department Agent**: candidates from the database, one valid choice, reason and citations. Needs: P8-T08, P7-T09
- [x] **P8-T10** Build the **Resolution Agent**: work order draft with checked citations and labelled suggestions. Needs: P8-T09

**Workflow and evaluation**

- [x] **P8-T11** Connect the agents in one sequential LangGraph graph. Use in-memory checkpoints in tests only. Needs: P8-T10, P8-T02
- [ ] **P8-T12** Create a labelled evaluation set covering all categories, input types and prompt injection attempts. Record baseline results. Needs: P8-T11
- [x] **P8-T13** Write `docs/agents.md`. Needs: P8-T12

### Files and modules

`llm/`, `workflow/state.py`, `workflow/graph.py`, `agents/base.py`, `agents/complaint/`, `agents/verification/`, `agents/prioritization/`, `agents/department/`, `agents/resolution/` (each with prompt, schema, tools and agent files), `services/scoring.py`, `tests/evaluation/agents/`.

### Integration requirements

- **API:** none. The graph runs only in tests and evaluation until Phase 9.
- **Database:** writes `agent_runs` and `priority_assessments`; reads reference data.
- **Modules:** each agent has only the service access listed in Section 8.3 of the architecture. Agents never change status or create work orders.

### Testing and validation

- Each agent with a fake LLM: valid output, invalid output, retries and final failure.
- Unknown departments, unretrieved citations and coordinates are all blocked (AC-08).
- The same scoring input always gives the same result (AC-07). Missing factors are never treated as zero.
- Complaints containing instructions to the AI do not change priority, routing or tools (AC-18).
- Account names and contact details never appear in LLM requests.

### Completion criteria and deliverables

**Deliverables:** five agents, scoring service, sequential graph, evaluation baseline.
**Checkpoint CP-8 (M3 Intelligence):** one complaint from each category produces a valid draft, all grounding tests pass, and the owner has reviewed the baseline results.

**Re-verified 2026-12-16.** Fixed: proximity to sensitive places was scored "none" without any data; measurements were masked as phone numbers; coordinates written in answer text were accepted; retries did not say what was wrong; omitted rating factors were accepted. Added tests that run the five agents on the real database. **Pending:** P8-T04 and P8-T12 need a Gemini or Claude key (the evaluation set exists, but has only run with a scripted model), so CP-8 is not passed. The `Other` category has no department and goes to staff review by design.

---

## Phase 9: Routing, checkpointing and HITL

**Objective:** make the workflow durable and keep people in control.
**Expected outcome:** real complaints run through the agents, pause for staff or citizens, survive restarts and create exactly one work order.

**Prerequisites:** CP-8, review thresholds or approval to review every work order in the pilot [PC-08], rejection reasons [PC-11], and the handling of C-02.

**Technologies and libraries:** LangGraph interrupts and its PostgreSQL checkpointer.

### Tasks

**Workflow**

- [x] **P9-T01** Build the routing functions for the nine review triggers, the "details still missing" reason and pilot approval. Needs: P8-T11
- [x] **P9-T02** Set up PostgreSQL checkpoints in their own schema, with a unique thread ID for each run. Needs: P8-T11
- [x] **P9-T03** Build the review service, with one open task for each run, step and cycle. Needs: P5-T03
- [x] **P9-T04** Add staff review to the graph using separate "open" and "wait" nodes. Needs: P9-T01, P9-T02, P9-T03
- [x] **P9-T05** Add citizen information requests, with one automatic request per run. The deadline stays disabled until PC-10 is decided. Needs: P9-T04
- [x] **P9-T06** Build work order creation and its graph step: one transaction, one per run, and only if the complaint is still active. Needs: P9-T04
- [x] **P9-T07** Connect complaint processing to the workflow, and add the resume job with one active job per run. Needs: P9-T05, P9-T06, P5-T13

**Decisions**

- [x] **P9-T08** Build the review APIs: queue, detail, and approve, edit, reject, confirm duplicate or request information. Save the decision before resuming. Needs: P9-T07
- [x] **P9-T09** Build continuation after edits, following the table in Section 11.2 of the architecture. Needs: P9-T08
- [x] **P9-T10** Link duplicates to a primary complaint, show its progress without personal details, and recalculate priority (C-05). Needs: P9-T08
- [x] **P9-T11** Build the citizen reply API, processing new files before resuming. Needs: P9-T07
- [x] **P9-T12** Handle withdrawal during processing or review by closing the run and its open tasks. Needs: P9-T07

**Interface and documentation**

- [x] **P9-T13** Build the staff review queue and detail pages, with evidence, citations, score details and review reason. Possible hazards appear first. Needs: P9-T09, P9-T10
- [x] **P9-T14** Build the citizen information request and reply page. Needs: P9-T11, P5-T15
- [x] **P9-T15** Write `docs/langgraph.md` and `docs/hitl.md`. Needs: P9-T14

### Files and modules

`workflow/routing.py`, `workflow/nodes.py`, `workflow/checkpoints.py`, `workflow/runner.py`, `support/hitl/`, `services/review.py`, `services/work_order.py` (creation only), `jobs/handlers.py`, `api/routes/reviews.py`, `frontend/src/features/reviews/`.

### Integration requirements

- **API:** `/reviews`, `/reviews/{id}/decision`, `/complaints/{id}/information-reply`.
- **Database:** `workflow_runs`, `review_tasks`, `information_requests`, `work_orders` and checkpoint tables.
- **Modules:** every status change uses the lifecycle service. Connects T2 to T11, and T18 for active runs.

### Testing and validation

- Each review trigger opens one task, and each decision continues correctly (AC-05).
- Stop the worker before and after every node and during review. Exactly one work order results (AC-06).
- Two staff members decide at once: one succeeds and the other receives a conflict (EC-21).
- Withdrawal at each step creates no work order (EC-22).
- With the LLM unavailable, complaints reach staff review (EC-17).

### Completion criteria and deliverables

**Deliverables:** durable workflow, staff review, citizen requests, work order creation.
**Checkpoint CP-9:** a complaint submitted in the browser is reviewed by staff and reaches `ASSIGNED`, including after a restart during review (E2E-3).

**Re-verified 2026-12-16.** Fixed: a repeated job could apply an earlier decision to a newer review; approval without a paused run stranded the complaint; agent records and scores were not saved until the run paused; approving a failed step skipped it; a department edit could skip verification and scoring; several responsible departments were not reviewed; possible duplicates were not stored, and unassigned complaints were never matched; a reply after a failed run started nothing; the review page sent unchanged fields as edits and never offered Decline Reopen; factors without data were lost on recalculation. Added workflow tests on PostgreSQL checkpoints. **Pending:** CP-9 in the browser with a real model; a test that kills the worker inside a step. `C-02` and `C-05` follow the proposed handling and `PC-08` review-everything, none yet confirmed.

---

## Phase 10: Work order lifecycle and resolution

**Objective:** complete the path from assigned work to closed complaint.
**Expected outcome:** departments manage their work, and citizens see, confirm and rate the result.

**Prerequisites:** CP-9. Reopening limits and automatic closure [PC-10] and SLA rules [PC-06] stay disabled until confirmed.

**Technologies and libraries:** existing stack only.

### Tasks

- [x] **P10-T01** Build work order list and detail APIs with department scope, filters and sorting. Needs: P9-T06
- [x] **P10-T02** Build start, note and completion actions. Completion requires a resolution note and accepts an optional photo. Needs: P10-T01, P5-T02
- [x] **P10-T03** Build return with a reason, which cancels the work order and opens a staff review. Needs: P10-T02, P9-T03
- [x] **P10-T04** Build manual assignment by staff for returned, reopened and AI-failed complaints. It creates a new work order and closes any paused run. Needs: P10-T03
- [x] **P10-T05** Build closure by the citizen or staff, and one rating with an optional comment. Needs: P10-T02
- [x] **P10-T06** Build reopening requests and the staff decision to reassign or decline. Needs: P10-T04, P10-T05
- [x] **P10-T07** Build staff overrides of priority and department, requiring a reason and keeping the original values. Needs: P10-T04
- [x] **P10-T08** Handle duplicates when their primary complaint is rejected or withdrawn (EC-13). Needs: P9-T10
- [x] **P10-T09** Build the officer's work order pages, including original and completion photos. Needs: P10-T03
- [x] **P10-T10** Build the citizen's resolution, rating and reopening views, and the staff manual assignment view. Needs: P10-T06, P10-T07
- [x] **P10-T11** Write `docs/work-orders.md` and update `docs/api.md`. Needs: P10-T10

### Files and modules

`services/work_order.py`, `services/feedback.py`, `services/complaint.py`, `api/routes/work_orders.py`, `frontend/src/features/work-orders/`, `frontend/src/features/feedback/`.

### Integration requirements

- **API:** `/work-orders/*`, `/complaints/{id}/close`, `/reopen`, `/feedback`.
- **Database:** work orders, notes and feedback. Complaint and work order statuses change in one transaction.
- **Modules:** connects T12 to T17 and T19. No AI is used after a work order is assigned.

### Testing and validation

- Complete, returned, reopened, reassigned and declined paths.
- Complaint and work order statuses always agree, including when actions happen at the same time.
- Officers cannot see or change another department's work. Internal notes never reach citizens.
- A second active work order is impossible. Earlier work orders are kept.

### Completion criteria and deliverables

**Deliverables:** full work order lifecycle, feedback, reopening, manual assignment.
**Checkpoint CP-10 (M4 Working end-to-end MVP):** E2E-4 passes in the browser using all required roles. **Stop for a full demonstration and owner approval before continuing.**

**Re-verified 2026-12-16.** Fixed: duplicates of a rejected or withdrawn complaint were never handled (added T20, approved by the owner); Staff could close an unreviewed complaint; simultaneous actions could read an old status or deadlock; an override during a paused run would be overwritten on approval; Staff had no work order screen; no priority filter or sorting in the list; completion photos appeared under the citizen's own evidence. Added Phase 10 tests, which did not exist. **Pending:** CP-10 (E2E-4 in the browser and the owner's demonstration); automated tests for the new screens.

---

## Phase 11: Integration and dashboards

**Objective:** complete the monitoring, administration and shared features.
**Expected outcome:** every MVP screen works with real data for all four roles.

**Prerequisites:** CP-10.

**Technologies and libraries:** Recharts, React Leaflet, existing stack.

### Tasks

- [x] **P11-T01** Build analytics queries: counts, trends, backlog, and median assignment and resolution times, with department scope and date range. Needs: P10-T06
- [x] **P11-T02** Build AI oversight queries: review rate, override rate by agent and returned work orders. Needs: P11-T01
- [x] **P11-T03** Build the GeoJSON complaint map API with visible area, filters and a result limit. Needs: P6-T03
- [x] **P11-T04** Build the dashboard with charts, text alternatives, and clear loading and empty states. Needs: P11-T02
- [x] **P11-T05** Build the complaint map with status, category and priority filters. Needs: P11-T03
- [x] **P11-T06** Build in-app notifications for status changes and information requests, without duplicates. Needs: P9-T07
- [x] **P11-T07** Build the Admin pages for users, categories, departments and configuration. Needs: P4-T10, P3-T11
- [x] **P11-T08** Build audit trail search by complaint, user, action and date. Needs: P11-T07
- [ ] **P11-T09** Review every screen for consistent errors, labels, AI suggestion markers and plain language. Needs: P11-T04, P11-T05, P11-T06, P11-T08
- [ ] **P11-T10** Fix keyboard, screen reader, contrast and 360 px layout issues. Needs: P11-T09
- [x] **P11-T11** Write `docs/analytics.md` and complete `docs/api.md`. Needs: P11-T09

### Files and modules

`services/analytics.py`, `services/notification.py`, `repositories/analytics.py`, `api/routes/analytics.py`, `api/routes/notifications.py`, `api/routes/admin_audit.py`, `frontend/src/features/dashboard/`, `features/admin/`, `features/notifications/`.

### Integration requirements

- **API:** `/analytics/*`, `/geo/complaints`, `/notifications`, `/admin/audit`.
- **Database:** direct queries on existing tables. Precomputed summaries only if measurements require them.
- **Modules:** the lifecycle service creates notifications in the same transaction as the status change.

### Testing and validation

- Dashboard figures match direct database counts on a known data set, for each role and date range (AC-15).
- Officers see only their department's figures and map markers.
- Map markers contain no citizen details.
- Automated and manual accessibility checks on every portal.

### Completion criteria and deliverables

**Deliverables:** dashboards, map, notifications, administration, audit search.
**Checkpoint CP-11 (M5 Complete MVP):** every MVP requirement has a working implementation, and no screen uses simulated data.

**Re-verified 2026-12-16.** Fixed: the "To date" filter left out its whole day; a priority or category override was also counted as a department override, and override rates could pass 100%; counts by department were missing; the Admin had no screen for category-to-department mappings, role changes or renaming departments; the pipeline simulation saved invented results over real ones (made a development-only preview that saves nothing, as the owner chose; removed on 2026-12-18 at the owner's request); notification types showed as raw codes; audit search needed internal ID numbers; the map had no date filter, truncation notice or text list. Added dashboard tests. **Pending:** CP-11 in the browser; the manual accessibility check (P11-T10: keyboard, screen reader, contrast, 360 px) is **not done**; no automated tests for these screens.

---

## Phase 12: Testing, security and optimization

**Objective:** prove that the MVP meets its acceptance criteria and is safe to pilot.
**Expected outcome:** a tested release candidate with recorded evidence and known limitations.

**Prerequisites:** CP-11 and agreed performance targets [PC-17].

**Technologies and libraries:** existing tools. [Proposed] Playwright for browser tests and Locust for load tests, as development dependencies only.

### Tasks

**Acceptance and AI quality**

- [x] **P12-T01** Automate the main browser journeys in Section 6. Needs: P11-T09
- [ ] **P12-T02** Run AC-01 to AC-18 and record evidence for each. Needs: P12-T01 (partly: see `docs/testing.md`)
- [ ] **P12-T03** Run the complete AI evaluation, compare it with the Phase 8 baseline and agree thresholds [PC-08, PC-20]. Needs: P8-T12, P11-T09 (blocked: needs an LLM key)

**Security and reliability**

- [x] **P12-T04** Test every permission for all roles, plus login, CSRF, upload and injection attacks. Needs: P11-T09
- [x] **P12-T05** Scan dependencies, licences and the repository for known vulnerabilities and secrets. Needs: P11-T09 (ChromaDB and orjson advisories open)
- [x] **P12-T06** Review logs, LLM requests, checkpoints and API responses for personal data. Needs: P11-T09
- [x] **P12-T07** Test failures of the database, worker, LLM, geocoder, ChromaDB and file storage. Needs: P12-T01

**Performance and release**

- [ ] **P12-T08** Create 100,000 fictional complaints, then measure API, submission, dashboard and AI processing times. Needs: P12-T01 (AI processing time not measured: needs a model)
- [x] **P12-T09** Improve only what misses its target, starting with queries and indexes. Needs: P12-T08
- [ ] **P12-T10** Fix defects, and repeat all affected tests. No critical or high security defect may remain. Needs: P12-T02, P12-T04, P12-T05, P12-T06, P12-T07, P12-T09 (open: ChromaDB advisories)
- [ ] **P12-T11** Complete `docs/testing.md`, check all documents against the code, and list known limitations. Needs: P12-T10 (`docs/testing.md` written; final check after P12-T10)

### Deferred: deployment

The project owner has postponed this work. **Do not start it without a new decision** [AD-10, U-01]. The list shows what will be needed:

- Hosting, data location, containers and CI/CD
- HTTPS, domain, production secrets and cookie settings
- Production file storage, geocoder and map tiles
- Daily backups and a tested restore
- Monitoring and alerts
- Malware scanning decision [AD-14]
- `docs/deployment.md`

### Files and modules

`backend/tests/`, `frontend/tests/e2e/`, `backend/scripts/generate_load_data.py`, `docs/testing.md`. Fixes in existing modules as needed.

### Integration requirements

- **API and database:** no new features. Changes are limited to fixes, indexes and query improvements.
- **Modules:** all modules tested together, using real AI providers with fictional data.

### Testing and validation

- Automated backend, frontend and browser tests all pass.
- Business rules, scoring, routing and permissions have at least 80% coverage (NFR-21).
- NFR-07 to NFR-10 are measured and reported, with the hardware used.
- Two API instances run correctly at the same time (NFR-11).

### Completion criteria and deliverables

**Deliverables:** acceptance report, security report, performance report, release candidate.
**Checkpoint CP-12 (M6 Release candidate):** AC-01 to AC-18 pass with evidence. NFR-01 and NFR-16 remain **pending** until deployment, so the system is not production ready.

---

## 6. Incremental end-to-end testing

Each stage repeats the earlier ones, so problems are found when modules are first connected.

| Stage | After | Journey | Modules joined |
|---|---|---|---|
| E2E-0 | P3 | Register, log in and open the correct portal | Frontend, API, database |
| E2E-1 | P5 | Submit every input type and see the complaint processed | + files, worker, processors |
| E2E-2 | P6, P7 | Search for an address and find its area; publish a policy and retrieve it | + GIS, RAG |
| E2E-3 | P9 | Submit, process with five agents, reply to a question, approve and assign; repeat with a restart | + agents, checkpoints, HITL |
| E2E-4 | P10 | Complete, confirm and rate; repeat with return, reassignment and reopening | + work orders, feedback |
| E2E-5 | P11 | Check that the same complaint appears correctly in the dashboard, map, notifications and audit trail | + analytics |
| E2E-6 | P12 | All acceptance criteria and failure tests | Whole system |

The standard test run uses fake AI and geocoding services, so it is fast, free and repeatable. Tests with real providers run separately, and their results are recorded.

---

## 7. Requirements coverage

### 7.1 Requirements by phase

| Phase | Requirements |
|---|---|
| 1 | NFR-05, NFR-20 |
| 2 | NFR-17, NFR-19 |
| 3 | FR-01, FR-02, FR-03, FR-04, NFR-02, NFR-03, NFR-04, NFR-06, NFR-22 |
| 4 | FR-57, FR-59, BR-02, BR-09, BR-16 |
| 5 | FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-12, FR-13, FR-14, FR-15, FR-16, FR-43, FR-45, AI-30, BR-01, NFR-12, NFR-15 |
| 6 | FR-06, FR-25, AI-20, AI-21, AI-22, AI-23, BR-03 |
| 7 | FR-58, AI-14, AI-15, AI-16, AI-17, AI-18, AI-19 |
| 8 | FR-18, FR-19, FR-23, FR-24, FR-26, FR-29, FR-32, FR-33, FR-37, AI-01, AI-02, AI-03, AI-04, AI-05, AI-06, AI-07, AI-08, AI-10, AI-12, AI-29, AI-30, AI-31, BR-07, BR-10, BR-11, BR-12, BR-14 |
| 9 | FR-20, FR-21, FR-27, FR-28, FR-30, FR-38, FR-44, AI-09, AI-11, AI-24, AI-25, AI-26, AI-27, AI-28, BR-04, BR-05, BR-06, BR-13, BR-15, NFR-13, NFR-14 |
| 10 | FR-31, FR-34, FR-35, FR-39, FR-40, FR-41, FR-48, FR-49, BR-08 |
| 11 | FR-46, FR-50, FR-51, FR-52, FR-53, FR-54, FR-60, NFR-18 |
| 12 | NFR-07, NFR-08, NFR-09, NFR-10, NFR-11, NFR-21 |
| Deferred | NFR-01, NFR-16 |

FR-41 is met by leaving the target date empty until SLA rules are confirmed.

### 7.2 Acceptance criteria

| Criterion | First tested | Criterion | First tested |
|---|---|---|---|
| AC-01 Submission | P5, completed in P6 | AC-10 Duplicates | P9 |
| AC-02 File validation | P5 | AC-11 Permissions | P3, extended in every phase |
| AC-03 Five agents | P8, completed in P9 | AC-12 Transitions | P5, completed in P10 |
| AC-04 Missing details | P9 | AC-13 Officer actions | P10 |
| AC-05 Review triggers | P9 | AC-14 Feedback and reopening | P10 |
| AC-06 Restart safety | P9 | AC-15 Dashboard accuracy | P11 |
| AC-07 Repeatable scoring | P8 | AC-16 Audit records | P3, completed in P11 |
| AC-08 Grounding | P8 | AC-17 LLM unavailable | P9, completed in P10 |
| AC-09 Retrieval | P7 | AC-18 Prompt injection | P8 |

All are repeated in P12-T02.

---

## 8. Risks, dependencies and fallbacks

### 8.1 Technical risks

| ID | Risk | Phase | Prevention | Fallback |
|---|---|---|---|---|
| R-01 | PostGIS is not available when needed | 4 | Decide U-01 during Phase 3 | Continue with Phase 2 and non-spatial work only |
| R-02 | Not enough disk or GPU memory for BGE-M3 | 7 | Check sizes first | Run it on the CPU |
| R-03 | LLM output is wrong or inconsistent | 8 | Structured output, database checks, evaluation set | Staff review of every work order |
| R-04 | A crash creates duplicate work orders | 9 | Unique constraints, repeatable steps, restart tests | Database constraint blocks the second one |
| R-05 | Confidence values are unreliable | 8, 9 | Set thresholds from test data; use rule-based triggers | Review everything |
| R-06 | OCR or speech recognition is weak in some languages | 5 | Test samples early [PC-15] | Ask the citizen for text |
| R-11 | All input processing depends on one provider. An outage or empty credit balance stops it | 5+ | Retries, usage tracking and a credit alert | Complaints are saved and wait, then go to staff review |
| R-12 | Sarvam's hosted image models do not recognize civic issues well enough | 5 | Compare models on sample photos first (P5-T10) | Use Gemini Vision for photos only, if you approve it |
| R-07 | Hybrid search is no better than simple search | 7 | Measure with labelled questions | Adjust chunking and tokenizer; report honestly |
| R-08 | A library does not support Windows or the chosen Python version | 1, 5, 7 | Test installation early; lock versions | Use another supported Python version |
| R-09 | A release breaks paused workflows | 9+ | Store the graph version with each run | Move old runs to staff review |
| R-10 | The plan grows beyond the MVP | All | Compare each task with a requirement ID | Move it to Section 9 |

### 8.2 External dependencies

| Dependency | Needed for | Fallback when unavailable |
|---|---|---|
| Sarvam API | Voice, documents, scans and photos | Fake service in development; staff review in use |
| Gemini and Claude APIs | The five agents | The other approved provider, after evaluation; otherwise staff review |
| Geocoder | Address search | Map pin |
| Map tiles | Map display | Address search |
| Model download | BGE-M3 | Keep a local copy after the first download |
| Official municipal data | Accurate routing, boundaries, policy and scoring | Labelled sample data, for development only |

### 8.3 Sensitive data rules

- Use only fictional complaints, photos and voices until PC-16 is approved.
- Set the Sarvam workspace to "No retention" for Model APIs before the first test. Document AI files are kept for 45 days unless an enterprise agreement changes it.
- Get written confirmation from Sarvam on whether customer data is used for training. Public sources disagree.
- Store secrets only in `.env`, which Git ignores.
- Never put real citizen data into tests, evaluation sets, logs or documentation.

---

## 9. Future enhancements

These are not part of any phase, and need approval before work begins:

| Enhancement | Reference |
|---|---|
| Anonymous complaints | FR-11 |
| Video uploads | FR-17 |
| Automatic splitting of multi-issue complaints | FR-22 |
| Work across several departments | FR-36 |
| Field worker assignment | FR-42 |
| Email, SMS and push notifications | FR-47 |
| SLA compliance reporting | FR-55 |
| Export, heatmaps and prediction | FR-56 |
| Parallel agent execution | AI-13 |
| AI comparison of before and after photos | AD-12 |
| Social media, SMS, IVR and call center intake | AD-13 |

---

## 10. Implementation roadmap

| Order | Phase | Tasks | Milestone | Main decision needed first |
|---|---|---|---|---|
| 1 | Repository and project setup | 8 | | Layout, tools, licence |
| 2 | Frontend initialization | 8 | | None |
| 3 | Backend, authentication and RBAC | 12 | | PC-12, PC-19 |
| 4 | Database design and migrations | 12 | **M1 Foundation** | U-01 PostGIS setup |
| 5 | Multimodal ingestion | 16 | | PC-14, PC-15, U-05 |
| 6 | GIS and jurisdiction | 9 | **M2 Intake** | AD-07, PC-03 |
| 7 | Municipal RAG | 12 | | AD-04, PC-04 |
| 8 | Five agents | 13 | **M3 Intelligence** | AD-09 |
| 9 | Routing and HITL | 15 | | PC-08, PC-11, C-02 |
| 10 | Work orders | 11 | **M4 Working end-to-end MVP** | C-05 |
| 11 | Integration and dashboards | 11 | **M5 Complete MVP** | None |
| 12 | Testing, security and optimization | 11 | **M6 Release candidate** | PC-17, PC-20 |
| | Deployment | Deferred | Production pilot | AD-10 |

**First step:** P1-T01, after you approve the repository layout and development tools.

---

## 11. Unresolved decisions

### 11.1 Needed to continue development

| ID | Decision | Needed before | Recommendation |
|---|---|---|---|
| U-02 | Repository layout and development tools | P1 | Section 4.1 and the tools listed in Phase 1 |
| U-03 | Project licence | P1 checkpoint | Your choice. Without PyMuPDF, AGPL is no longer a factor |
| PC-19 | Permission matrix | P3 | Approve Section 7 of the requirements |
| PC-12, PC-13 | Account rules and password recovery | P3 | Account required; Admin-issued reset code |
| U-01 | How PostGIS and ChromaDB run in development | P4 (PostGIS), P7 (ChromaDB) | Postponed by the owner; decide during P3 |
| PC-14 | File types and limits | P5 | Approve the proposed limits |
| PC-15 | Supported languages | P5 | Choose from the 22 Indian languages and English that Sarvam supports |
| U-05 | Sarvam-hosted model for photos | P5-T10 | Test `gemma4` first, then `glm5.3-flash` |
| AD-08 | File storage | P5 (development), deployment | Private local folder for development |
| AD-09 | LLM for each agent | P8 | Choose by evaluation. The Whisper part is no longer needed |
| AD-07 | Geocoder and map tiles | P6 | Public OpenStreetMap services for light development only |
| PC-01, PC-02 | Categories, departments and responsibilities | P8 | Sample data until supplied |
| PC-03 | Boundaries | P6 | Sample data until supplied |
| AD-04, PC-04 | BM25 tokenizer; policy documents | P7 | Choose after languages are known; sample documents until supplied |
| PC-09 | Duplicate distance and time window | P8 | Configurable sample values |
| PC-08, PC-11 | Review thresholds; rejection reasons | P9 | Review every work order in the pilot |
| C-02, C-05 | Corrections proposed in Section 3 | P9 | Accept the proposed handling |

PC-18 (technical choices) is covered by the individual `AD` and `U` items in this section.

### 11.2 Needed before real use

| ID | Decision |
|---|---|
| PC-05 | Official scoring factors, weights and levels |
| PC-06 | SLA rules, if target dates are wanted |
| PC-07 | Hazard definition, escalation and emergency guidance |
| PC-10 | Reply deadline, reopening limits and automatic closure |
| PC-16 | Privacy, retention, data location, and data sharing with Sarvam and LLM providers (C-10) |
| PC-17 | Expected load and performance targets |
| PC-20 | Evaluation data and AI quality targets |
| AD-10 | Hosting, containers, CI/CD and monitoring |
| AD-14 | Malware scanning |

### 11.3 Kept out of the MVP unless you decide otherwise

AD-11 (historical complaints in RAG), AD-12 (photo comparison) and AD-13 (extra intake channels).
