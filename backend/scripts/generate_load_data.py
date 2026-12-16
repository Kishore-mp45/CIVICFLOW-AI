"""Fill a TEST database with fictional complaints for load testing (P12-T08).

    uv run python scripts/generate_load_data.py --count 100000

It reads TEST_DATABASE_URL only, and refuses a database whose name does not end in _test.
The sample data must already be loaded (tests/e2e_server.py does that).
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

CITIZENS = """
INSERT INTO users (email, password_hash, role, is_active)
SELECT 'load.citizen' || n || '@example.com', 'x', 'citizen', true
FROM generate_series(1, 2000) n
ON CONFLICT DO NOTHING
"""

COMPLAINTS = """
WITH c AS (SELECT array_agg(id) ids FROM users WHERE email LIKE 'load.citizen%'),
     k AS (SELECT array_agg(id) ids FROM categories)
INSERT INTO complaints (citizen_id, description, location, location_source, category_id,
                        status, priority_level, created_at)
SELECT c.ids[1 + n % array_length(c.ids, 1)],
       '[SAMPLE] Load test complaint ' || n,
       ST_SetSRID(ST_MakePoint(78.0 + random() * 0.1, 20.0 + random() * 0.2), 4326),
       'map_pin',
       k.ids[1 + n % array_length(k.ids, 1)],
       (ARRAY['SUBMITTED','UNDER_REVIEW','ASSIGNED','IN_PROGRESS','RESOLVED','CLOSED'])[1 + n % 6],
       (ARRAY['low','medium','high','critical'])[1 + n % 4],
       now() - random() * interval '365 days'
FROM generate_series(1, :count) n, c, k
"""

WORK_ORDERS = """
WITH d AS (SELECT array_agg(id) ids FROM departments)
INSERT INTO work_orders (complaint_id, department_id, status, title, summary, priority_level,
                         created_at, completed_at, resolution_note)
SELECT m.id, d.ids[1 + m.id % array_length(d.ids, 1)],
       CASE m.status WHEN 'ASSIGNED' THEN 'OPEN' WHEN 'IN_PROGRESS' THEN 'IN_PROGRESS'
                     ELSE 'COMPLETED' END,
       '[SAMPLE] Load work order', '[SAMPLE] Load test work.', m.priority_level,
       m.created_at + interval '4 hours',
       CASE WHEN m.status IN ('RESOLVED', 'CLOSED') THEN m.created_at + interval '2 days' END,
       CASE WHEN m.status IN ('RESOLVED', 'CLOSED') THEN '[SAMPLE] Done.' END
FROM complaints m, d
WHERE m.status IN ('ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')
  AND starts_with(m.description, '[SAMPLE] Load')
"""

RUNS = """
INSERT INTO workflow_runs (complaint_id, graph_version, status, thread_id)
SELECT id, '1', 'completed', gen_random_uuid() FROM complaints WHERE id % 3 = 0
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Load fictional complaints into the test DB.")
    parser.add_argument("--count", type=int, default=100_000)
    args = parser.parse_args()

    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(
        Path(__file__).resolve().parents[2] / ".env"
    ).get("TEST_DATABASE_URL")
    if not url or not (make_url(url).database or "").endswith("_test"):
        print("TEST_DATABASE_URL must name a database ending in _test.", file=sys.stderr)
        return 1

    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(CITIZENS))
        connection.execute(text(COMPLAINTS), {"count": args.count})
        connection.execute(text(WORK_ORDERS))
        connection.execute(text(RUNS))
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("ANALYZE"))
        for table in ("complaints", "work_orders", "workflow_runs"):
            total = connection.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            print(f"{table}: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
