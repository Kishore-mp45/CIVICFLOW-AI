"""Retrieval check on the official Coimbatore documents, using the live database and ChromaDB.

Not part of the standard test run: it needs the official documents indexed and active (see
scripts/index_official_policies.py), ChromaDB running and the BGE-M3 model. Run from backend/:
  uv run python tests/evaluation/retrieval/eval_official.py

A question counts as answered when one of the top 5 passages is on an expected page of the
expected document AND contains the expected words. Questions marked "none" must return no
passage at all: the documents do not cover them, so any answer would be invented.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.support.rag.retriever import retrieve_policy_passages

CHARTER = "Citizen's Charter"
STREETS = "Complete Streets"


@dataclass(frozen=True)
class Case:
    question: str
    document: str  # part of the document title, or "none"
    pages: tuple[int, ...] = ()
    words: tuple[str, ...] = ()
    kind: Literal["answer", "none"] = "answer"


CASES: tuple[Case, ...] = (
    Case("How long does the corporation take to fill a pothole?", CHARTER, (34, 35), ("10 days",)),
    Case(
        "How quickly must a leak in the water main be stopped?", CHARTER, (8, 9, 10), ("24 hours",)
    ),
    Case("Time limit to clear a drainage blockage or leakage", CHARTER, (12, 13), ("24 hours",)),
    Case(
        "A manhole lid is missing on the road, how soon is it replaced?",
        CHARTER,
        (34, 35),
        ("3 days",),
    ),
    Case(
        "Replacement of a missing manhole lid on a sewer connection",
        CHARTER,
        (12, 13),
        ("24 hours",),
    ),
    Case(
        "Garbage has not been collected, what is the response time?",
        CHARTER,
        (17, 18),
        ("24 Hours",),
    ),
    Case("Removal of a dead animal from the street", CHARTER, (17, 18), ("Dead animals",)),
    Case("Street light not burning on a main road", CHARTER, (34, 35), ("street lights",)),
    Case(
        "Who do I contact first if the garbage is not cleared?",
        CHARTER,
        (18, 19),
        ("Sanitary Inspectors",),
    ),
    Case("Who do I contact first for a road complaint?", CHARTER, (36,), ("Junior Engineer",)),
    Case("Removal of an encroachment that blocks traffic", CHARTER, (34, 35), ("encroachments",)),
    Case("Can I complain by SMS or on the corporation website?", CHARTER, (43, 44), ("SMS",)),
    Case("Who takes complaints on holidays?", CHARTER, (46,), ("holiday",)),
    Case("What must citizens not throw into the sewage lines?", CHARTER, (14,), ("sewage",)),
    Case(
        "Time limit for patch repairs to a carriageway or footpath", STREETS, (51, 52), ("1 week",)
    ),
    Case(
        "How many days to fill a pothole under the Complete Streets policy?",
        STREETS,
        (51, 52),
        ("2 days",),
    ),
    Case(
        "Replacement of a damaged storm water drain chamber cover", STREETS, (51, 52), ("chamber",)
    ),
    Case(
        "Which agency maintains street lights, and which maintains drains?",
        STREETS,
        (50, 51),
        ("Agencies",),
    ),
    Case("How should street maintenance be prioritised?", STREETS, (17, 18, 50), ("priorit",)),
    Case("Desilting of storm water drains how often", STREETS, (51, 52), ("desilting",)),
    Case(
        "Pothole on my street, in how many days will it be repaired?",
        CHARTER,
        (34, 35),
        ("10 days",),
    ),
    Case(
        "Water is polluted in the pipe, how soon is it fixed?", CHARTER, (8, 9, 10), ("24 hours",)
    ),
    Case("Sewage overflowing on the road, time to attend", CHARTER, (12, 13), ("24 hours",)),
    Case("Water stagnating on the road after rain", CHARTER, (34, 35), ("24 Hours",)),
    Case("Debris dumped on the road side removal period", CHARTER, (34, 35), ("1 week",)),
    Case("Public toilet blocked, how soon is it cleared?", CHARTER, (17, 18), ("24 Hours",)),
    Case("Hand pump repair time", CHARTER, (8, 9, 10), ("3 days",)),
    Case("Septic tank cleaning request how many days", CHARTER, (12, 13), ("2 days",)),
    Case("Whom to call about water supply problems first", CHARTER, (10,), ("J.E",)),
    Case(
        "What help does the corporation expect from citizens on waste?",
        CHARTER,
        (18, 19),
        ("Segregate",),
    ),
    Case(
        "Who is responsible for repairing road cuts made by telecom or water agencies?",
        STREETS,
        (50, 51, 52),
        ("Line agencies",),
    ),
    Case(
        "Obstruction on the road how fast must it be removed", STREETS, (51, 52), ("obstruction",)
    ),
    Case("Kerb repair time limit", STREETS, (51, 52), ("1 week",)),
    Case("Encroachment clearance on footpaths policy", STREETS, (17, 18), ("ncroachment",)),
    Case("Manhole covers on streets should be", STREETS, (17, 18), ("manhole",)),
    Case("What is the fine for riding without a helmet?", "none", kind="none"),
    Case("Rules for tree cutting permission", "none", kind="none"),
    Case("How are property tax defaults penalised under this policy?", "none", kind="none"),
    Case("Mobile phone tower installation approval", "none", kind="none"),
    Case("How do I get a birth certificate?", "none", kind="none"),
    Case("How do I apply for a trade licence?", "none", kind="none"),
    Case("When are children immunised at the dispensary?", "none", kind="none"),
    Case("What is the penalty for building without approval?", "none", kind="none"),
    Case("Where can I park my car near the market?", "none", kind="none"),
    Case("What are the school timings in the city?", "none", kind="none"),
    Case("How do I renew my driving licence?", "none", kind="none"),
    Case("Can I get a refund on my water bill?", "none", kind="none"),
    Case("Which hospital has an ambulance service?", "none", kind="none"),
    Case("What is the bus fare to the airport?", "none", kind="none"),
    Case("How do I register a marriage?", "none", kind="none"),
    Case("What is the property tax rate for commercial buildings?", "none", kind="none"),
    Case("Tell me about the history of Coimbatore", "none", kind="none"),
    Case("What is the weather forecast for tomorrow?", "none", kind="none"),
    Case("How do I apply for a building plan approval?", "none", kind="none"),
    Case("What is the rain water harvesting subsidy?", "none", kind="none"),
    Case("How much does a death certificate cost?", "none", kind="none"),
    Case("Which vaccines are given to infants?", "none", kind="none"),
    Case("Procedure to get a new ration card", "none", kind="none"),
    Case("Compensation for injury caused by a pothole", "none", kind="none"),
    Case("How to register a complaint against a police officer", "none", kind="none"),
    Case("What is the maximum speed limit in the city?", "none", kind="none"),
    Case("Can I keep cattle in my house?", "none", kind="none"),
    Case("How are street vendors licensed?", "none", kind="none"),
    Case("Rules for putting up advertisement hoardings", "none", kind="none"),
    Case("What is the electricity tariff for homes?", "none", kind="none"),
    Case("How do I report a stray dog bite?", "none", kind="none"),
    Case("What are the working hours of the corporation office?", "none", kind="none"),
    Case("Mosquito fogging schedule in my ward", "none", kind="none"),
    Case("Which zone does Gandhipuram belong to?", "none", kind="none"),
    Case("Procedure to demolish a dangerous building", "none", kind="none"),
    Case("How can I pay my taxes online?", "none", kind="none"),
    Case("Free Wi-Fi hotspots in the city", "none", kind="none"),
    Case("Which companies supply solar panels?", "none", kind="none"),
    Case("How to apply for a job in the corporation", "none", kind="none"),
    Case("Cost of a new water connection deposit", "none", kind="none"),
)


def main() -> int:
    settings = get_settings()
    hits = answerable = rejected = negatives = 0
    with Session(get_engine()) as session:
        for case in CASES:
            result = retrieve_policy_passages(session, case.question, settings=settings, top_k=5)
            if case.kind == "none":
                negatives += 1
                ok = result.status == "none_found"
                rejected += ok
                shown = "none_found" if ok else f"ANSWERED p{result.passages[0].page_start}"
            else:
                answerable += 1
                ok = any(
                    case.document in p.document_title
                    and p.page_start is not None
                    and p.page_end is not None
                    and any(p.page_start <= page <= p.page_end for page in case.pages)
                    and all(w.lower() in p.text.lower() for w in case.words)
                    for p in result.passages
                )
                hits += ok
                where = [f"{p.page_start}-{p.page_end}" for p in result.passages]
                shown = f"{result.status} pages {where}"
            print(f"{'PASS' if ok else 'FAIL'}  {case.question[:62]:<62} {shown}")
    print(
        f"\nRecall@5: {hits}/{answerable}   Unanswerable correctly refused: {rejected}/{negatives}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
