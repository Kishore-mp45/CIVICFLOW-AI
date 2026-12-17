"""Time the running test server (NFR-07, NFR-08, NFR-10, NFR-11).

    uv run python -m tests.performance.measure --url http://127.0.0.1:8010

Start tests/e2e_server.py first. --second also checks that one login works on two instances.
"""

import argparse
import random
import statistics
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from tests.conftest import PASSWORD

STAFF = "sample.staff@example.com"
CITIZEN = "sample.citizen@example.com"


def signed_in(url: str, email: str) -> httpx.Client:
    client = httpx.Client(
        base_url=url + "/api/v1",
        timeout=60,
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=200),
    )
    client.post("/auth/login", json={"email": email, "password": PASSWORD}).raise_for_status()
    client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
    return client


def report(name: str, times: list[float], errors: int) -> None:
    times.sort()
    p95 = times[max(0, int(len(times) * 0.95) - 1)]
    print(
        f"{name:<34} n={len(times):<5} median={statistics.median(times) * 1000:7.0f} ms "
        f"p95={p95 * 1000:7.0f} ms errors={errors}"
    )


def run(name: str, client: httpx.Client, users: int, total: int, **request: object) -> None:
    errors = 0

    def once(_: int) -> float:
        nonlocal errors
        started = time.perf_counter()
        headers = {"Idempotency-Key": uuid.uuid4().hex}  # ignored by reads
        response = client.request(headers=headers, **request)  # type: ignore[arg-type]
        errors += response.status_code >= 400
        return time.perf_counter() - started

    with ThreadPoolExecutor(users) as pool:
        report(f"{name} ({users} at once)", list(pool.map(once, range(total))), errors)


def steady(client: httpx.Client, paths: list[str], users: int = 100, seconds: int = 60) -> None:
    """Each user opens a page, reads it for 5 to 10 seconds, then opens another."""
    times: list[float] = []
    errors = 0
    finish = time.monotonic() + seconds

    def user(_: int) -> None:
        nonlocal errors
        time.sleep(random.uniform(0, 5))  # noqa: S311 - timing only
        while time.monotonic() < finish:
            started = time.perf_counter()
            response = client.get(random.choice(paths))  # noqa: S311
            times.append(time.perf_counter() - started)
            errors += response.status_code >= 400
            time.sleep(random.uniform(5, 10))  # noqa: S311

    with ThreadPoolExecutor(users) as pool:
        list(pool.map(user, range(users)))
    report(f"mixed reads ({users} users reading)", times, errors)


def main() -> None:
    parser = argparse.ArgumentParser(description="Time the test server.")
    parser.add_argument("--url", default="http://127.0.0.1:8010")
    parser.add_argument("--second", help="URL of a second instance on the same database")
    args = parser.parse_args()
    staff = signed_in(args.url, STAFF)

    reads = {
        "complaint list": "/complaints?page_size=20",
        "work order list": "/work-orders?page_size=20",
        "dashboard": "/analytics/dashboard",
        "map": "/geo/complaints",
        "notifications count": "/notifications/unread-count",
    }
    for name, path in reads.items():
        run(name, staff, 1, 5, method="GET", url=path)
    # The dashboard adds up every complaint, so it is timed with fewer people (NFR-10).
    quick = {name: path for name, path in reads.items() if name != "dashboard"}
    for name, path in quick.items():
        run(name, staff, 100, 200, method="GET", url=path)
    run("dashboard", staff, 10, 30, method="GET", url=reads["dashboard"])
    steady(staff, list(quick.values()))

    citizen = signed_in(args.url, CITIZEN)
    form = {
        "description": "[SAMPLE] A pothole by the market",
        "latitude": "20.05",
        "longitude": "78.05",
        "location_source": "map_pin",
        "privacy_consent": "true",
    }
    run("submission", citizen, 1, 20, method="POST", url="/complaints", data=form)
    run("submission", citizen, 25, 100, method="POST", url="/complaints", data=form)

    if args.second:
        other = httpx.Client(base_url=args.second + "/api/v1", cookies=staff.cookies, timeout=60)
        print("same login on the second instance:", other.get("/auth/me").status_code)


if __name__ == "__main__":
    main()
