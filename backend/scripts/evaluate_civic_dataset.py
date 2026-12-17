"""Test the system with 10 cases from the Kaggle "Civic Issues Multimodal Dataset".

Dataset: kaggle.com/datasets/dalviashish/civic-issues-multimodal-dataset (CC BY-SA 4.0).
Download and unzip it outside the repository, then:

    uv run python scripts/evaluate_civic_dataset.py --dataset <unzipped folder>

8 cases are in the system's scope (4 potholes, 4 garbage: the only two of its categories that the
dataset covers) and 2 are out of scope, which should end up as "Other" with a person deciding.
Each goes through upload validation, photo preparation, Sarvam and the five agents, using the
database's own categories and departments. These are paid or rate-limited services. Nothing is
saved in the database.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session

from app.agents.complaint.tools import list_active_categories
from app.agents.department.tools import find_candidate_departments
from app.core.config import get_settings
from app.db.session import get_engine
from app.llm.client import get_llm_client, model_for_agent
from app.processing.pipeline import _read_file
from app.processing.sarvam_client import SarvamClient
from app.support.files.validation import IncomingFile, check_files
from app.workflow import routing
from app.workflow.graph import run_sequential_workflow
from app.workflow.state import make_initial_state

OUTPUT = Path(__file__).resolve().parents[2] / "storage" / "evaluation"
# The dataset has no coordinates, so every case uses one point inside a sample ward.
LATITUDE, LONGITUDE = 20.05, 78.15


IN_SCOPE = {"Pothole and Road Damage": "Pothole", "Solid Waste and Garbage": "Garbage"}
IN_SCOPE_EACH, OUT_OF_SCOPE = 4, 2


def pick_cases(dataset: Path, seed: int) -> list[dict[str, str]]:
    with (dataset / "civic_multimodal_dataset.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    by_category: dict[str, list[dict[str, str]]] = {}
    for row in sorted(rows, key=lambda r: r["image_filename"]):
        by_category.setdefault(row["complaint_category"], []).append(row)
    chooser = random.Random(seed)  # noqa: S311 - a repeatable sample, not security
    cases = [
        {**case, "expected": expected}
        for name, expected in IN_SCOPE.items()
        for case in chooser.sample(by_category[name], IN_SCOPE_EACH)
    ]
    outside = sorted(set(by_category) - set(IN_SCOPE))
    cases += [
        {**chooser.choice(by_category[name]), "expected": "Other"}
        for name in chooser.sample(outside, OUT_OF_SCOPE)
    ]
    return cases


def read_photo(path: Path, sarvam: SarvamClient, categories: list[str]) -> dict[str, Any]:
    data = path.read_bytes()
    settings = get_settings()
    checked = check_files([IncomingFile(path.name, data)], settings)[0]
    upload = SimpleNamespace(
        id=1,
        storage_key=path.name,
        media_kind="image",
        content_type=checked.type.content_type,
        original_name=path.name,
    )
    storage = SimpleNamespace(read=lambda _key: data)
    found = _read_file(upload, storage, sarvam, [c.lower() for c in categories])  # type: ignore[arg-type]
    return {
        "kind": found.kind,
        "file_id": 1,
        "content": found.content,
        "data": found.data,
        "quality_flags": list(found.quality_flags or []),
        "processor": found.processor,
    }


def new_state(description: str, parts: list[dict[str, Any]]) -> Any:
    state = make_initial_state(
        complaint_id=0,
        reference="EVAL",
        workflow_run_id=0,
        graph_version="eval",
        thread_id="eval",
        description=description,
        parts=parts,
        file_ids=[],
        latitude=LATITUDE,
        longitude=LONGITUDE,
        location_source="map_pin",
    )
    # Without these IDs the agents write no rows.
    state["identity"].update(complaint_id=None, workflow_run_id=None)
    return state


def review_reasons(state: Any) -> dict[str, list[str]]:
    """What would have stopped this complaint for a person, step by step."""
    checks = {
        "complaint": routing.route_after_complaint,
        "verification": routing.route_after_verification,
        "prioritization": routing.route_after_prioritization,
        "department": routing.route_after_department,
    }
    found = {step: list(check(state).reasons) for step, check in checks.items()}
    return {step: reasons for step, reasons in found.items() if reasons}


def run_case(case: dict[str, str], dataset: Path, session: Session) -> dict[str, Any]:
    settings = get_settings().model_copy(update={"places_lookup_url": ""})
    llm = get_llm_client(settings)
    started = time.perf_counter()
    categories = {name: number for number, name, _ in list_active_categories(session)}
    photo = read_photo(dataset / case["image_path"], SarvamClient(settings), list(categories))
    state = new_state(case["issue_description"], [photo])
    result = run_sequential_workflow(state, session=session, settings=settings, llm_client=llm)

    complaint = result.get("complaint") or {}
    priority = result.get("prioritization") or {}
    draft = (result.get("resolution") or {}).get("work_order_draft") or {}
    owners = find_candidate_departments(
        session, category_id=categories.get(case["expected"]), area_id=None
    )
    return {
        "file": case["image_filename"],
        "in_scope": case["expected"] != "Other",
        "dataset_category": case["complaint_category"],
        "expected_category": case["expected"],
        "expected_department": owners[0][1] if owners else None,
        "expected_severity": case["severity_label"],
        "model": model_for_agent(settings, "complaint"),
        "text": case["issue_description"],
        "photo_summary": photo["content"],
        "photo_category": (photo["data"] or {}).get("issue_category"),
        "photo_flags": photo["quality_flags"],
        "category": complaint.get("category_name"),
        "level": priority.get("level"),
        "score": priority.get("score"),
        "missing_factors": priority.get("missing_factors"),
        "department": (result.get("department") or {}).get("department_name"),
        "title": draft.get("title"),
        "summary": draft.get("summary"),
        "actions": [a["action"] for a in draft.get("recommended_actions", [])],
        "citations": len(draft.get("citations", [])),
        "review": review_reasons(result),
        "errors": [str(e.get("error"))[:300] for e in result["control"]["errors"]],
        "seconds": round(time.perf_counter() - started, 1),
    }


def report(results: list[dict[str, Any]]) -> str:
    inside = [r for r in results if r["in_scope"]]
    outside = [r for r in results if not r["in_scope"]]

    def share(rows: list[dict[str, Any]], test: Any) -> str:
        return f"{sum(1 for r in rows if test(r))} of {len(rows)}"

    def right(key: str, expected: str) -> Any:
        return lambda r: str(r[key] or "").lower() == str(r[expected] or "").lower()

    levels = ("low", "medium", "high", "critical")
    gaps = [
        levels.index(r["level"]) - levels.index(r["expected_severity"].lower())
        for r in inside
        if r["level"]
    ]
    models = ", ".join(sorted({r["model"] for r in results}))
    category = right("category", "expected_category")
    photo = right("photo_category", "expected_category")
    department = right("department", "expected_department")
    drafted = share(inside, lambda r: r["title"])
    close = sum(abs(g) <= 1 for g in gaps)
    untouched = share(outside, lambda r: not r["department"] and not r["title"])
    lines = [
        f"# Civic dataset test: {len(results)} cases",
        "",
        f"Agent model: {models}",
        "",
        "## In scope",
        f"- Correct category (photo and text): {share(inside, category)}",
        f"- Correct category (photo alone): {share(inside, photo)}",
        f"- Correct department: {share(inside, department)}",
        f"- Work order drafted: {drafted}",
        f"- Priority within one level of dataset severity: {close} of {len(gaps)}",
        "",
        "## Out of scope",
        f'- Classed as "Other": {share(outside, category)}',
        f"- No department or work order made up: {untouched}",
        "",
        "## Cases",
        "| File | Scope | Expected | Got | Department | Severity | Priority | Review |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        review = ", ".join(sorted({x for group in r["review"].values() for x in group}))
        lines.append(
            f"| {r['file']} | {'in' if r['in_scope'] else 'out'} | {r['expected_category']} "
            f"| {r['category']} | {r['department']} | {r['expected_severity']} | {r['level']} "
            f"| {review} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    cases = pick_cases(args.dataset, args.seed)
    model = model_for_agent(get_settings(), "complaint")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    name = model.rsplit("/", 1)[-1].replace(":", "-")
    saved = OUTPUT / f"civic_scope_seed{args.seed}_{name}.jsonl"
    done: dict[str, dict[str, Any]] = {}
    if saved.exists():  # resume: cases that failed are run again
        for line in saved.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not row["errors"]:
                done[row["file"]] = row

    for number, case in enumerate(cases, start=1):
        if case["image_filename"] in done:
            continue
        with Session(get_engine()) as session:
            try:
                row = run_case(case, args.dataset, session)
            finally:
                session.rollback()
        with saved.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(
            f"{number}/{len(cases)} {row['file']}: {row['category']} | {row['level']} "
            f"| {row['seconds']} s | errors={len(row['errors'])}",
            flush=True,
        )
        if any("429" in e or "rate limit" in e.lower() for e in row["errors"]):
            print("Stopped: the model's rate limit was reached. Run again later to resume.")
            break
        done[row["file"]] = row

    finished = [done[c["image_filename"]] for c in cases if c["image_filename"] in done]
    if not finished:
        print("No case finished.")
        return 1
    text = report(finished)
    saved.with_suffix(".md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
