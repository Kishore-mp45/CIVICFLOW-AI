# Sample data

Everything here is **made up** and exists only so the system can be developed and tested
before the municipality supplies its real data (departments, boundaries, policies).

- Names are marked `[SAMPLE]` so they can never be mistaken for real records.
- The sample scoring configuration is flagged `is_sample`, and the application refuses to
  start in production while it is the active one (BR-16).
- The seed script (`backend/scripts/seed_sample_data.py`) refuses to run in production.

Load it with `uv run python scripts/seed_sample_data.py` from the `backend` folder. It can be
run again safely; it only adds what is missing.
