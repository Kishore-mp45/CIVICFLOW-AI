# Testing, security and performance

State on 2026-12-16 (Phase 12). **This is not a release candidate yet**: the items under
[Still open](#still-open) must be closed first. Deployment is deferred.

## How to run

| What | Command | From |
|---|---|---|
| Backend tests | `uv run pytest` (needs `TEST_DATABASE_URL`) | `backend/` |
| Coverage | `uv run --with pytest-cov pytest --cov=app --cov-report=term-missing` | `backend/` |
| Frontend tests | `npm test` | `frontend/` |
| Browser journeys | `npm run test:e2e` (uses the installed Edge; `E2E_BROWSER_CHANNEL=chrome` for Chrome) | `frontend/` |
| Test server | `uv run python -m tests.e2e_server --port 8010` | `backend/` |
| Load data | `uv run python scripts/generate_load_data.py --count 100000` | `backend/` |
| Timings | `uv run python -m tests.performance.measure --url http://127.0.0.1:8010` | `backend/` |

The test server runs the API and worker with a **scripted** language model, a fake Sarvam, a fake
geocoder and no policy search. It rebuilds the **test** database when it starts (`--keep` leaves the
data), and never touches the development database. Do not run it and `pytest` at the same time.

## Results

| Check | Result |
|---|---|
| Backend | 892 passed; 12 real Sarvam tests skipped (they spend credit) |
| Frontend | 120 passed |
| Browser journeys | 3 passed: submission to rated and closed complaint, portal access, 360 px screens |
| Coverage (NFR-21, at least 80%) | 82% overall; routing 87%, review 82%, work orders 82%, lifecycle 95%, scoring 95%, permissions 100% |

## Acceptance criteria

"Scripted" means the check passes with the scripted model, which says nothing about how well a real
model performs.

| AC | State | Evidence or gap |
|---|---|---|
| AC-01 Submission, each input type | Partly | `test_intake.py` (every file type, fake Sarvam); browser journey (text). No browser run with files |
| AC-02 File validation | Pass | `test_files.py`, `test_intake.py` |
| AC-03 Five agents, each category | Scripted, partly | `test_agents.py` covers the pothole path only |
| AC-04 Missing details | Scripted | `test_workflow.py`, `test_review_api.py` |
| AC-05 Review triggers | Scripted | `test_routing.py` (each trigger), `test_workflow.py`, `test_review_api.py` |
| AC-06 Restart safety | Partly | Each step rebuilds the graph from its checkpoint in `test_workflow.py`; no real process was killed |
| AC-07 Repeatable scoring | Pass | `test_agent_guardrails.py` |
| AC-08 Grounding | Scripted | `test_agents.py`, `test_agent_guardrails.py` |
| AC-09 Retrieval | Pass | `test_rag.py`; comparison in `docs/rag.md` |
| AC-10 Duplicates | Partly | `test_workflow.py`, `test_work_orders.py`, scope tests. The second reporter's view is not tested end to end |
| AC-11 Permission matrix | Pass | `test_security.py` (every route, every role), `test_permissions.py`, `test_repositories.py` |
| AC-12 Transitions | Pass | `test_intake.py::test_the_rules_of_the_table` |
| AC-13 Officer actions | Pass | `test_work_orders.py`, `test_review_api.py`, browser journey |
| AC-14 Confirm, rate, reopen | Pass | `test_work_orders.py`, browser journey |
| AC-15 Dashboard accuracy | Pass | `test_dashboard.py` |
| AC-16 Audit | Partly | Audit entries cannot be changed, and main actions are asserted; not every change is |
| AC-17 LLM unavailable | Scripted | `test_workflow.py` |
| AC-18 Prompt injection | **Not proven** | Fencing and validation are tested; resistance needs a real model |

## Security

**Tested:** every route against every role and signed-out visitors; CSRF on every change; hostile
search text; contact details absent from model requests, checkpoints and logs; database, storage,
model, geocoder, vector store and worker failures.

**Fixed in Phase 12:** phone numbers and emails typed into a complaint were stored in workflow
checkpoints. They are now masked before entering the workflow. The complaint record keeps the
original. Checkpoints written **before** this fix still hold the unmasked text.

**Scans:** no secrets found in the repository; `.env` is ignored by Git. `npm audit` is clean.

**Open advisories (no fixed version listed on 2026-12-16):**

| Package | Advisory | Exposure here |
|---|---|---|
| chromadb 1.5.9 (server) | CVE-2026-45829, code injection **without login**; CVE-2026-45830, -45831, -45833, access control and code injection | Critical if the server is reachable. Run it with `--host 127.0.0.1` and never expose the port |
| orjson 3.13.0 (used only by chromadb) | CVE-2026-111182, -111186, -111189, -120506 | Only data exchanged with our own Chroma server |

**Licences:** `psycopg` is LGPL-3.0 (used unmodified as a library). `sarvamai` declares no licence.
The project has no licence yet.

## Performance

Measured on an Intel Core i5-13420H with 24 GB of memory, Windows 11, one API process, PostgreSQL
and the load generator on the same computer, 100,000 fictional complaints.

| Target | Measured (p95) | Result |
|---|---|---|
| NFR-07 reads under 500 ms, 100 users | 71 ms with 100 users pausing 5 to 10 s between pages | Met |
| Same, 100 requests at the same instant | 1.3 to 2.6 s, no errors | Above target in bursts |
| NFR-08 submission under 2 s | 1.2 s with 25 at once | Met |
| NFR-10 dashboard under 3 s | 2.5 s for one viewer | Met |
| Same, 10 viewers at the same instant | 9.6 s | **Not met under this load** |
| NFR-09 AI processing under 2 min | Not measured | Needs a real model |
| NFR-11 two instances | One login works on both | Met |

**Fixed in Phase 12:** with 100,000 complaints the dashboard failed every time (one query passed
every complaint ID as a parameter), and concurrent requests stalled because there were more request
threads than database connections.

## Known limitations

- The agents have only run with a scripted model. There is no real-model baseline or threshold.
- The dashboard adds up every complaint on each load. Many simultaneous viewers need a date range,
  caching or stored summaries.
- Browser journeys cover the main path. Return, reassignment, reopening and duplicates are tested
  through the API only. Uploads are not tried in a browser.
- The 360 px check looks only for sideways scrolling. Keyboard, screen reader and contrast checks
  (NFR-18) are still manual and not done.
- NFR-01 (HTTPS) and NFR-16 (backups, availability) wait for deployment.

## Still open

1. An LLM key: AI evaluation (P12-T03), AC-03, AC-18 and NFR-09.
2. ~~An owner decision on the ChromaDB advisories~~ Decided 2026-12-17: accepted for development
   with local-only access (`CHROMA_HOST` is enforced). Revisit before deployment.
3. The manual screen and accessibility review (P11-T09, P11-T10).
4. The partly covered acceptance criteria above.
5. Agreed performance and AI quality targets (PC-17, PC-20).

## Sample test on a public dataset

`backend/scripts/evaluate_civic_dataset.py --dataset <folder>` runs 10 cases from the Kaggle *Civic Issues Multimodal Dataset* (CC BY-SA 4.0, not stored in this repository) through Sarvam and the five agents: 4 potholes and 4 garbage (in scope; the dataset has no drainage, streetlight or water leakage) and 2 from other categories (out of scope). Nothing is saved in the database; results go to `storage/evaluation/`. It spends Sarvam credit and about 46 Groq requests. It is a smoke test, not an accuracy measure.
