# CivicFlow AI

An agentic AI platform that turns citizen complaints about municipal issues (potholes, garbage, drainage, streetlights, water leakage and more) into trackable work orders.

**Status:** early development. Phases 1 (setup), 2 (frontend shell), 3 (backend, sign in and permissions) and 4 (database schema) are done, except for the licence choice. No complaint features exist yet. See `IMPLEMENTATION_PLAN.md` for the roadmap.

## Project documents

| File | Purpose |
|---|---|
| `CLAUDE.md` | Approved stack, architecture rules and working instructions |
| `PROJECT_REQUIREMENTS.md` | Requirements, permissions, lifecycle and acceptance criteria |
| `SYSTEM_ARCHITECTURE.md` | System design and open architecture decisions |
| `IMPLEMENTATION_PLAN.md` | Phase-by-phase tasks and milestones |

## Prerequisites (Windows)

- [Git](https://git-scm.com/)
- [uv](https://docs.astral.sh/uv/), which manages Python and the virtual environment. **Use uv, not pip.**
- Python 3.11. uv uses an installed 3.11, or downloads one if it is missing.
- [Node.js](https://nodejs.org/) 22 or newer, for the frontend.

- [PostgreSQL](https://www.postgresql.org/download/windows/) 16 or newer (18 was used) **with PostGIS** (3.x). Install PostGIS with Stack Builder, which comes with the PostgreSQL installer: choose your server, then "Spatial Extensions".

Later phases also need a Sarvam API key (input processing).

## Backend setup

### 1. Install

Run these from the repository root in PowerShell or Git Bash:

```bash
cd backend
uv sync                      # creates backend/.venv from uv.lock and installs everything
cd ..
copy .env.example .env       # Git Bash: cp .env.example .env
```

### 2. Create the databases

**Easiest on Windows (also works if you forgot the `postgres` password):** open PowerShell as Administrator and run
`powershell -ExecutionPolicy Bypass -File "C:\CIVICFLOW-AI\scripts\windows\setup-database.ps1"`.
It creates the role, both databases and PostGIS, and writes a `.env` with the passwords, so you can skip steps 2 and 3 below. Otherwise, do it by hand:

Run this once as the PostgreSQL administrator (pgAdmin's Query Tool, or `psql -U postgres`).
Choose your own password:

```sql
CREATE ROLE civicflow LOGIN PASSWORD 'choose-a-password';
CREATE DATABASE civicflow OWNER civicflow;
CREATE DATABASE civicflow_test OWNER civicflow;
```

Then switch to **each** of the two new databases and enable PostGIS (only an administrator can):

```sql
\c civicflow
CREATE EXTENSION postgis;
\c civicflow_test
CREATE EXTENSION postgis;
```

In pgAdmin, open a Query Tool on each database and run just `CREATE EXTENSION postgis;`.

### 3. Fill in `.env`

Open `.env` and set `DATABASE_URL` and `TEST_DATABASE_URL` with your password, and `JWT_SECRET` to a random
value (the command is in the file). `.env` is ignored by Git and must never be committed.

### 4. Build the tables and create the first Admin

```bash
cd backend
uv run python scripts/check_database.py     # confirms the connection, PostGIS and permissions
uv run alembic upgrade head
uv run python scripts/create_admin.py you@example.com     # asks for a password
```

### Optional: load fictional sample data

For development only. Adds sample departments, categories, a made-up city with wards, sample users and sample scoring values, all labelled SAMPLE. It refuses to run in production, and it can be run again safely.

```bash
uv run python scripts/seed_sample_data.py --dev-password "a-password-for-all-sample-users"
```

Without `--dev-password`, the sample users get no password and the script prints a one-time code for each.

### 5. Run the API and the background worker

```bash
uv run uvicorn app.main:create_app --factory --reload     # http://localhost:8000
```

In a second terminal, start the worker, which reads photos, recordings and documents with Sarvam (needs `SARVAM_API_KEY` in `.env`; without it complaints are still accepted and wait in the queue):

```bash
uv run python -m app.worker
```

Interactive API pages: http://localhost:8000/api/docs. With the frontend running too
(`npm run dev` in `frontend/`), open http://localhost:5173 and sign in.

`uv run` always uses `backend/.venv`, so activating it is optional. To activate it anyway in PowerShell: `backend\.venv\Scripts\Activate.ps1`.

## Daily commands

Run from the `backend` folder:

| Task | Command |
|---|---|
| Run tests | `uv run pytest` |
| Check style and common errors | `uv run ruff check .` |
| Format code | `uv run ruff format .` |
| Check formatting only | `uv run ruff format --check .` |
| Check types | `uv run mypy app tests` |
| Add a runtime package | `uv add <package>` |
| Add a development package | `uv add --dev <package>` |
| Apply database migrations | `uv run alembic upgrade head` |
| Run the background worker | `uv run python -m app.worker` |
| Run ChromaDB (policy search) | `uv run chroma run --path ../storage/chroma --host 127.0.0.1 --port 8001` |
| Real Sarvam tests (spend a little credit) | `RUN_SARVAM_TESTS=1 uv run pytest -m sarvam` |
| Compare photo models | `uv run python scripts/compare_photo_models.py --photos <folder>` |
| Create a migration after changing a model | `uv run alembic revision --autogenerate -m "what changed"` (then read it before committing) |

Before finishing any task, the tests, `ruff check`, `ruff format --check` and `mypy` must all pass.

**Database tests:** the tests that need PostgreSQL run only when `TEST_DATABASE_URL` is set (in `.env` or the environment). Without it they are skipped, and the summary says so. The database named there is **erased and rebuilt on every run**, and the tests refuse to touch any database whose name does not end in `_test`.

## Frontend setup

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

The dev server forwards `/api` requests to the backend (`API_PROXY_TARGET` in `.env`, default `http://localhost:8000`), so the browser only talks to one address and login cookies work. Start the backend first, or sign in will fail.

Run from `frontend/`:

| Task | Command |
|---|---|
| Run tests | `npm test` |
| Check style and common errors | `npm run lint` |
| Check formatting | `npm run format:check` |
| Format code | `npm run format` |
| Production build | `npm run build` |
| Browser journeys (rebuilds the test database) | `npm run test:e2e` |

Load and timing tools are described in [docs/testing.md](docs/testing.md).

**Windows note:** use `npm test`, not `npx vitest`. Vitest 5.1 fails to start from a path with a lower-case drive letter (`c:\`), which VS Code terminals often use. `npm test` starts it from the canonical path.

UI components come from [shadcn/ui](https://ui.shadcn.com/) and live in `frontend/src/components/ui/`. Add more with `npx shadcn@latest add <name>`, then check the result: the controls are customized to a 44px minimum size.

## Configuration

All settings come from environment variables or the `.env` file in the repository root, and are validated when the application starts. A missing required value stops startup with a clear message. `.env.example` lists every variable with a placeholder value, and is updated whenever a new setting is added. Variables starting with `VITE_` are visible in the browser and must never hold secrets.

## Disk space

About 29 GB was free on the first development computer, which is enough, but plan for these downloads in Phase 7:

- **BGE-M3** embedding model: roughly 2.3 GB.
- **PyTorch**, needed to run BGE-M3: several GB. The exact size depends on whether the GPU build is installed, and will be measured then.

Speech, document and photo processing run on the Sarvam API, so they need no local models.

## Licence

Not chosen yet. The project owner decides (task P1-T03 in `IMPLEMENTATION_PLAN.md`).
