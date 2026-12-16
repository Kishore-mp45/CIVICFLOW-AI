<div align="center">

# 🏙️ CivicFlow AI

**An agentic AI platform that turns citizen complaints into trackable municipal work orders.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-PostGIS-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-5_agents-1C3C3C)
![Status](https://img.shields.io/badge/status-prototype-orange)

[Features](#-features) · [How it works](#-how-it-works) · [Tech stack](#-tech-stack) · [Quick start](#-quick-start) · [Configuration](#-configuration) · [Testing](#-testing) · [Documentation](#-documentation)

</div>

---

## 📖 Overview

Residents report potholes, uncollected garbage, blocked drains, broken streetlights and water leaks in many forms: a few typed lines, a photo, a voice note or a scanned letter. Someone then has to read each one, judge how urgent it is, find the right department and follow it up.

CivicFlow AI does the reading and drafting, and leaves the decisions to people. Five AI agents understand the complaint, check it, rate its impact, pick a department and draft a work order. Staff review the result, officers carry out the work, and the citizen can follow every step.

> [!NOTE]
> **Project status: working prototype, not production ready.**
> The application works end to end and passes its automated tests, but the AI agents have so far run only with a scripted test model, not a live Gemini or Claude model. All sample departments, areas, policies and scoring values are fictional. See [Project status](#-project-status).

## ✨ Features

| For | What they can do |
|---|---|
| 👤 **Citizen** | Submit complaints as text, photo, audio, PDF or DOCX with a map location; answer follow-up questions; track progress; confirm, rate or reopen |
| 🗂️ **Municipal Staff** | Review AI results; approve, edit or reject; handle duplicates; assign work manually; see the dashboard and map |
| 🔧 **Department Officer** | Receive notifications; start, annotate, complete or return work orders; see their own department's figures |
| 🛡️ **Admin** | Manage users, departments, categories, configuration and policy documents; search the audit trail |

**Across the platform**

- 🎙️ **Multilingual intake:** speech in Tamil, English, Hindi, Malayalam and Telugu
- 🗺️ **Location intelligence:** PostGIS jurisdiction lookup, nearby and duplicate detection
- 📚 **Grounded answers:** hybrid search (BM25 + BGE-M3 vectors, fused with RRF) over municipal policy, with citations
- 🧑‍⚖️ **Human in the loop:** durable pause and resume that survives restarts
- 🧮 **Explainable priority:** the score is calculated by Python from agent ratings, never invented by the model
- 🧾 **Accountability:** append-only audit trail of AI results, human decisions and status changes
- 🔒 **Security:** four-role access control, record-level scoping, CSRF protection, rate limits and upload validation

## ⚙️ How it works

```mermaid
flowchart LR
    A[Citizen<br/>text · photo · audio · document] --> B[FastAPI<br/>access control]
    B --> C[Multimodal processing<br/>Sarvam AI]
    C --> D[LangGraph workflow]
    D --> E[Staff review]
    E --> F[Work order]
    F --> G[Officer resolves]
    G --> H[Citizen confirms]
```

### The five agents

| # | Agent | Responsibility |
|---|---|---|
| 1 | **Complaint** | Extracts the category, description and location clues |
| 2 | **Verification** | Checks completeness, consistency, location and possible duplicates |
| 3 | **Prioritization** | Rates severity and impact; Python computes the final score |
| 4 | **Department** | Matches an existing department, supported by retrieved policy |
| 5 | **Resolution** | Drafts the actionable work order |

Low confidence, hazards, contradictions, duplicates, unclear locations and failures all send the complaint to a person instead of guessing.

### Complaint lifecycle

```mermaid
stateDiagram-v2
    direction LR
    [*] --> SUBMITTED
    SUBMITTED --> PROCESSING
    PROCESSING --> NEEDS_INFO
    NEEDS_INFO --> PROCESSING
    PROCESSING --> UNDER_REVIEW
    UNDER_REVIEW --> ASSIGNED
    ASSIGNED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
    CLOSED --> [*]
```

Complaints can also end as rejected, duplicate or withdrawn.

## 🧰 Tech stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite (JavaScript), Tailwind CSS, shadcn/ui, React Router, Axios, React Leaflet, Recharts |
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, GeoAlchemy2, Alembic |
| AI orchestration | LangGraph, LangChain; Gemini or Claude |
| Input processing | Sarvam AI (speech, documents, OCR, photos), OpenCV (photo preparation) |
| Retrieval | ChromaDB, BGE-M3, BM25, Reciprocal Rank Fusion |
| Data | PostgreSQL + PostGIS, local file storage (development) |
| Maps | Leaflet, OpenStreetMap |
| Quality | pytest, Ruff, mypy, Vitest, Playwright, ESLint, Prettier |

## 📋 Requirements

### Software

| Requirement | Version | Notes |
|---|---|---|
| [Git](https://git-scm.com/) | any recent | |
| [uv](https://docs.astral.sh/uv/) | any recent | Manages Python and the virtual environment. **Use uv, not pip.** |
| Python | 3.11 | uv downloads it if missing |
| [Node.js](https://nodejs.org/) | 22+ | |
| [PostgreSQL](https://www.postgresql.org/download/) | 16+ (18 used) | |
| PostGIS | 3.x | Windows: install through Stack Builder → "Spatial Extensions" |

The project was developed on Windows 11. Commands below work in PowerShell unless noted.

### API keys

| Key | Needed for | Without it |
|---|---|---|
| `SARVAM_API_KEY` | Reading audio, photos and documents (background worker) | Complaints are accepted and wait in the queue |
| `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` | The five agents | Complaints go to staff for manual handling |

### Disk space

Allow several gigabytes beyond the normal installs for PyTorch and the BGE-M3 embedding model (about 2.3 GB), which is downloaded on first use of policy search.

## 🚀 Quick start

### 1. Clone and install

```powershell
git clone https://github.com/Kishore-mp45/CIVICFLOW-AI.git
cd CIVICFLOW-AI

cd backend
uv sync                  # creates backend/.venv and installs dependencies
cd ../frontend
npm install
cd ..
copy .env.example .env   # macOS/Linux: cp .env.example .env
```

### 2. Create the databases

**Windows shortcut** (PowerShell as Administrator, from the repository root). It creates the role, both databases and PostGIS, and writes `.env`:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\windows\setup-database.ps1
```

<details>
<summary><b>Manual setup</b> (any operating system)</summary>

<br>

Run as the PostgreSQL administrator (`psql -U postgres` or pgAdmin), with your own password:

```sql
CREATE ROLE civicflow LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE civicflow OWNER civicflow;
CREATE DATABASE civicflow_test OWNER civicflow;

\c civicflow
CREATE EXTENSION postgis;
\c civicflow_test
CREATE EXTENSION postgis;
```

In pgAdmin, open a Query Tool on each database and run `CREATE EXTENSION postgis;`.

</details>

### 3. Configure

In `.env`, set at least:

```ini
DATABASE_URL=postgresql+psycopg://civicflow:<password>@localhost:5432/civicflow
TEST_DATABASE_URL=postgresql+psycopg://civicflow:<password>@localhost:5432/civicflow_test
JWT_SECRET=<a long random value>
SARVAM_API_KEY=<your key>
GEMINI_API_KEY=<your key>      # or ANTHROPIC_API_KEY with LLM_DEFAULT_MODEL=claude:<model>
```

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

### 4. Prepare the database

```powershell
cd backend
uv run python scripts/check_database.py     # connection, PostGIS and permissions
uv run alembic upgrade head
```

Then choose **one**:

```powershell
# A) Demo data: a fictional city, departments, users and example complaints
uv run python scripts/seed_demo_data.py --dev-password "choose-a-dev-password"

# B) Empty system with your own first Admin
uv run python scripts/create_admin.py you@example.com
```

### 5. Run

Open a terminal for each:

| # | Service | Folder | Command |
|---|---|---|---|
| 1 | API | `backend` | `uv run uvicorn app.main:create_app --factory --reload` |
| 2 | Background worker | `backend` | `uv run python -m app.worker` |
| 3 | Policy search (optional) | `backend` | `uv run chroma run --path ../storage/chroma --host 127.0.0.1 --port 8001` |
| 4 | Web app | `frontend` | `npm run dev` |

Then open **http://localhost:5173**. Interactive API documentation is at http://localhost:8000/api/docs.

> [!WARNING]
> Keep ChromaDB bound to `127.0.0.1` and never expose its port. The version in use has unpatched security advisories, including code execution without login. See [docs/testing.md](docs/testing.md#security).

### Demo accounts

With demo or sample data loaded, sign in with the password you chose:

| Role | Email |
|---|---|
| Admin | `sample.admin@example.com` |
| Municipal Staff | `sample.staff@example.com` |
| Officer (Roads) | `sample.officer.roads@example.com` |
| Officer (Water) | `sample.officer.water@example.com` |
| Citizen | `sample.citizen@example.com` |

These are for local development only. The seed scripts refuse to run in production.

## 🔧 Configuration

All settings come from environment variables or the root `.env` file, and are validated at startup. [`.env.example`](.env.example) lists every one with a placeholder.

| Group | Main variables |
|---|---|
| Application | `APP_ENV`, `LOG_LEVEL`, `ALLOWED_ORIGINS` |
| Database | `DATABASE_URL`, `TEST_DATABASE_URL` |
| Sign-in | `JWT_SECRET`, `JWT_EXPIRY_MINUTES`, `COOKIE_SECURE`, `RATE_LIMIT_*` |
| Sarvam | `SARVAM_API_KEY`, `SARVAM_STT_MODEL`, `SARVAM_VISION_MODEL` |
| Agents | `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `LLM_DEFAULT_MODEL` |
| Uploads | `FILE_STORAGE_PATH`, `MAX_IMAGES`, `MAX_AUDIO_SECONDS`, `MAX_DOCUMENT_PAGES` |
| Maps | `VITE_MAP_TILE_URL`, `VITE_MAP_CENTER`, `GEOCODER_*` |
| Policy search | `CHROMA_HOST`, `CHROMA_PORT`, `RAG_*` |

> [!IMPORTANT]
> Never commit `.env`. Variables starting with `VITE_` are visible in the browser and must never hold secrets. The default OpenStreetMap tile and geocoding servers are for light development use only.

## 🧪 Testing

From `backend/`:

```powershell
uv run pytest                  # tests
uv run ruff check .            # lint
uv run ruff format --check .   # formatting
uv run mypy app tests          # types
```

From `frontend/`:

```powershell
npm test                 # unit and component tests
npm run lint
npm run format:check
npm run build
npm run test:e2e         # browser journeys, using the installed Microsoft Edge
```

> [!CAUTION]
> The database named in `TEST_DATABASE_URL` is **erased and rebuilt** by the backend tests and browser journeys. Its name must end in `_test`. Without it, database tests are skipped.

Tests use a fake Sarvam service and a scripted model, so they cost nothing. Real Sarvam tests are opt-in: `RUN_SARVAM_TESTS=1 uv run pytest -m sarvam`.

> [!TIP]
> On Windows use `npm test`, not `npx vitest`, which fails from a lower-case drive path (`c:\`).

## 📁 Project structure

```text
CIVICFLOW-AI/
├── backend/
│   ├── app/
│   │   ├── api/           # REST routes and access checks
│   │   ├── agents/        # The five agents: prompt, tools, schema
│   │   ├── workflow/      # LangGraph state, routing, checkpoints
│   │   ├── services/      # Business rules
│   │   ├── repositories/  # Scoped database queries
│   │   ├── processing/    # Sarvam and multimodal processing
│   │   ├── support/       # GIS, retrieval, file storage, review
│   │   ├── db/            # Models and sessions
│   │   └── worker.py      # Background jobs
│   ├── migrations/        # Alembic
│   ├── scripts/           # Setup, seeding, imports
│   └── tests/             # Unit, integration, performance, evaluation
├── frontend/
│   ├── src/               # API layer, features, pages, components
│   └── tests/e2e/         # Playwright journeys
├── docs/                  # Module documentation
├── sample-data/           # Fictional data only
└── scripts/windows/       # Database setup helper
```

## 📚 Documentation

| Topic | Document |
|---|---|
| Requirements, permissions, business rules | [PROJECT_REQUIREMENTS.md](PROJECT_REQUIREMENTS.md) |
| System design and decisions | [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) |
| Phase-by-phase plan | [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) |
| API | [docs/api.md](docs/api.md) |
| Database | [docs/database-schema.md](docs/database-schema.md) |
| Agents and workflow | [docs/agents.md](docs/agents.md) · [docs/langgraph.md](docs/langgraph.md) · [docs/hitl.md](docs/hitl.md) |
| Intake, GIS and retrieval | [docs/multimodal-processing.md](docs/multimodal-processing.md) · [docs/gis.md](docs/gis.md) · [docs/rag.md](docs/rag.md) |
| Work orders and analytics | [docs/work-orders.md](docs/work-orders.md) · [docs/analytics.md](docs/analytics.md) |
| Security and testing | [docs/security.md](docs/security.md) · [docs/testing.md](docs/testing.md) |

## 🚧 Project status

**Done:** authentication and access control, multimodal intake, GIS, hybrid retrieval, five-agent workflow, human review, work orders and feedback, dashboards, map, notifications, administration, and automated security, performance and browser checks.

**Still open**

- [ ] Evaluate the agents with a real Gemini or Claude model
- [ ] Manual accessibility and screen review
- [ ] Resolve or replace the ChromaDB advisories
- [ ] Confirm municipal rules and data: departments, boundaries, policies, scoring, SLAs
- [ ] Privacy and data retention decisions before using real citizen data
- [ ] Deployment: HTTPS, hosting, backups and monitoring
- [ ] Choose a licence

Measured results and known limitations are in [docs/testing.md](docs/testing.md).

## 📄 Licence

No licence has been chosen yet, so all rights are reserved by the project owner.
