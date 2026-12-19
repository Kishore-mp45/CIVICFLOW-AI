"""Offline retrieval evaluation (Recall@5 for BM25, Vector, and RRF Hybrid search).

Run from the backend folder:
  uv run python tests/evaluation/retrieval/eval_retrieval.py
  uv run python tests/evaluation/retrieval/eval_retrieval.py --real-embeddings
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from app.support.rag.bm25 import BM25Index
from app.support.rag.chunking import ChunkDraft, PageContent, chunk_pages
from app.support.rag.embeddings import BgeM3EmbeddingModel, EmbeddingModelAPI, FakeEmbeddingModel
from app.support.rag.fusion import reciprocal_rank_fusion
from app.support.rag.vector_store import InMemoryVectorStore, VectorChunk

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_POLICY_PATH = REPO_ROOT / "sample-data" / "policies" / "sample_municipal_sop.md"


@dataclass(frozen=True)
class EvalQuery:
    """Labelled positive or negative retrieval test case."""

    query_id: str
    query: str
    expected_section_markers: tuple[str, ...] = ()
    expected_keywords: tuple[str, ...] = ()
    is_negative: bool = False


EVAL_QUERIES: tuple[EvalQuery, ...] = (
    EvalQuery(
        query_id="Q01",
        query="Who handles complaints on National Highways or private gated societies?",
        expected_section_markers=("1.2", "Jurisdiction"),
        expected_keywords=("NHAI", "Resident Welfare Association"),
    ),
    EvalQuery(
        query_id="Q02",
        query="What is the response SLA and escalation trigger for critical priority complaints?",
        expected_section_markers=("1.3", "Priority Tiers"),
        expected_keywords=("12 hours", "Department Head"),
    ),
    EvalQuery(
        query_id="Q03",
        query="When should potholes be patched with cold-mix asphalt instead of hot-mix?",
        expected_section_markers=("2.2", "Repair Materials"),
        expected_keywords=("cold-mix asphalt", "monsoon"),
    ),
    EvalQuery(
        query_id="Q04",
        query="What completion evidence is required before closing a pothole work order?",
        expected_section_markers=("2.3", "Evidence Requirements"),
        expected_keywords=("geotagged", "barricades"),
    ),
    EvalQuery(
        query_id="Q05",
        query="How deep must a pothole be to be classified as a critical road hazard?",
        expected_section_markers=("2.1", "Severity Classification"),
        expected_keywords=("15 cm", "manhole"),
    ),
    EvalQuery(
        query_id="Q06",
        query="What equipment clears blocked stormwater drains and culverts during waterlogging?",
        expected_section_markers=("3.1", "Blocked Drains"),
        expected_keywords=("suction-cum-jetting", "culverts"),
    ),
    EvalQuery(
        query_id="Q07",
        query="What is the response time for missing RCC drain slabs on walkways?",
        expected_section_markers=("3.2", "Open Drain Covers"),
        expected_keywords=("steel warning plates", "RCC"),
    ),
    EvalQuery(
        query_id="Q08",
        query="How should raw sewage overflow mixing with drinking water trenches be handled?",
        expected_section_markers=("3.3", "Sewage Backflow"),
        expected_keywords=("bleaching powder", "Water Quality Testing Unit"),
    ),
    EvalQuery(
        query_id="Q09",
        query="When must pre-monsoon desilting be finished and where does excavated silt go?",
        expected_section_markers=("3.4", "Pre-Monsoon Desilting"),
        expected_keywords=("May 31", "disposal"),
    ),
    EvalQuery(
        query_id="Q10",
        query="What is the SLA for missed door-to-door garbage collection or overflowing bins?",
        expected_section_markers=("4.1", "Door-to-Door Collection"),
        expected_keywords=("compactor bins", "09:00"),
    ),
    EvalQuery(
        query_id="Q11",
        query="How fast must dead animal carcasses or biomedical waste be handled?",
        expected_section_markers=("4.3", "Hazardous, Biomedical"),
        expected_keywords=("Veterinary Sanitation Squad", "biomedical"),
    ),
    EvalQuery(
        query_id="Q12",
        query="What is the restoration SLA when three or more consecutive streetlights are out?",
        expected_section_markers=("5.1", "Single-Lamp Outages"),
        expected_keywords=("feeder pillar", "24 hours"),
    ),
    EvalQuery(
        query_id="Q13",
        query="What emergency steps apply to exposed live streetlight wires or sparking boxes?",
        expected_section_markers=("5.2", "Exposed Live Wires"),
        expected_keywords=("5-meter safety perimeter", "1 hour"),
    ),
    EvalQuery(
        query_id="Q14",
        query="How quickly must a burst water main be isolated by valve-turners?",
        expected_section_markers=("6.1", "Burst Mains"),
        expected_keywords=("valve-turners", "trunk main"),
    ),
    EvalQuery(
        query_id="Q15",
        query="What residual chlorine target and tanker rules apply to contaminated tap water?",
        expected_section_markers=("6.3", "Water Contamination"),
        expected_keywords=("0.2 to 0.5 mg/L", "tankers"),
    ),
    EvalQuery(
        query_id="Q16",
        query="Within how many days can a citizen reopen a resolved complaint if repair failed?",
        expected_section_markers=("7.3", "Reopen Policy"),
        expected_keywords=("14 days", "expedited"),
    ),
    EvalQuery(
        query_id="N01",
        query="How do I apply for an international passport renewal at the consulate?",
        is_negative=True,
    ),
    EvalQuery(
        query_id="N02",
        query="What is the federal income tax deduction for long-term capital gains?",
        is_negative=True,
    ),
    EvalQuery(
        query_id="N03",
        query="Which university offers scholarships for quantum computing PhD students?",
        is_negative=True,
    ),
    EvalQuery(
        query_id="N04",
        query="How do I reset my personal smartphone mobile banking PIN?",
        is_negative=True,
    ),
)


@dataclass(frozen=True)
class QueryEvalDetail:
    """Per-query evaluation outcomes across all three retrieval strategies."""

    query_id: str
    is_negative: bool
    bm25_hit: bool
    vector_hit: bool
    hybrid_hit: bool
    hybrid_rejected: bool


@dataclass(frozen=True)
class EvalReport:
    """Aggregated Recall@5 and negative rejection metrics."""

    chunk_count: int
    positive_count: int
    negative_count: int
    bm25_recall_at_5: float
    vector_recall_at_5: float
    hybrid_recall_at_5: float
    negative_rejection_rate: float
    details: list[QueryEvalDetail]


def _chunk_matches_query(chunk: ChunkDraft, query: EvalQuery) -> bool:
    haystack = " ".join(
        part for part in (chunk.heading_path, chunk.section, chunk.text) if part
    ).lower()
    section_ok = any(marker.lower() in haystack for marker in query.expected_section_markers)
    keyword_ok = any(keyword.lower() in haystack for keyword in query.expected_keywords)
    return section_ok and keyword_ok


def run_evaluation(
    *,
    policy_path: Path = DEFAULT_POLICY_PATH,
    embedder: EmbeddingModelAPI | None = None,
    queries: tuple[EvalQuery, ...] = EVAL_QUERIES,
    top_k: int = 5,
    candidate_k: int = 20,
    min_vector_similarity: float = 0.47,
    min_bm25_score: float = 0.5,
) -> EvalReport:
    """Chunk the sample policy document and compute Recall@5 for BM25, vector, and RRF."""
    markdown_text = policy_path.read_text(encoding="utf-8")
    chunks = chunk_pages([PageContent(page_number=1, markdown=markdown_text)])
    chunks_by_id: dict[int, ChunkDraft] = {chunk.chunk_index + 1: chunk for chunk in chunks}

    bm25_index = BM25Index()
    bm25_index.build([(cid, chunk.text) for cid, chunk in chunks_by_id.items()])

    resolved_embedder = embedder or FakeEmbeddingModel()
    vector_store = InMemoryVectorStore()
    ordered_cids = list(chunks_by_id.keys())
    embeddings = resolved_embedder.embed_documents([chunks_by_id[cid].text for cid in ordered_cids])
    vector_chunks = [
        VectorChunk(
            chunk_id=cid,
            document_id=1,
            version_id=1,
            chunk_index=chunks_by_id[cid].chunk_index,
        )
        for cid in ordered_cids
    ]
    vector_store.upsert_chunks(vector_chunks, embeddings)

    details: list[QueryEvalDetail] = []
    for item in queries:
        bm25_matches = bm25_index.search(item.query, top_k=candidate_k)
        query_vec = resolved_embedder.embed_query(item.query)
        vector_matches = vector_store.query(
            query_vec,
            active_version_ids=[1],
            top_k=candidate_k,
        )
        fused = reciprocal_rank_fusion(
            [
                [match.chunk_id for match in vector_matches],
                [match.chunk_id for match in bm25_matches],
            ],
            k=60,
        )

        bm25_top = [match.chunk_id for match in bm25_matches[:top_k]]
        vector_top = [match.chunk_id for match in vector_matches[:top_k]]
        hybrid_top = [cid for cid, _ in fused[:top_k]]

        vec_scores = {match.chunk_id: match.score for match in vector_matches}
        bm25_scores = {match.chunk_id: match.score for match in bm25_matches}

        passing_hybrid = [
            cid
            for cid, _ in fused
            if vec_scores.get(cid, 0.0) >= min_vector_similarity
            and bm25_scores.get(cid, 0.0) >= min_bm25_score
        ][:top_k]

        if item.is_negative:
            details.append(
                QueryEvalDetail(
                    query_id=item.query_id,
                    is_negative=True,
                    bm25_hit=False,
                    vector_hit=False,
                    hybrid_hit=False,
                    hybrid_rejected=len(passing_hybrid) == 0,
                )
            )
        else:
            details.append(
                QueryEvalDetail(
                    query_id=item.query_id,
                    is_negative=False,
                    bm25_hit=any(_chunk_matches_query(chunks_by_id[cid], item) for cid in bm25_top),
                    vector_hit=any(
                        _chunk_matches_query(chunks_by_id[cid], item) for cid in vector_top
                    ),
                    hybrid_hit=any(
                        _chunk_matches_query(chunks_by_id[cid], item) for cid in hybrid_top
                    ),
                    hybrid_rejected=False,
                )
            )

    positives = [d for d in details if not d.is_negative]
    negatives = [d for d in details if d.is_negative]
    pos_total = len(positives) or 1
    neg_total = len(negatives) or 1

    return EvalReport(
        chunk_count=len(chunks),
        positive_count=len(positives),
        negative_count=len(negatives),
        bm25_recall_at_5=sum(1 for d in positives if d.bm25_hit) / pos_total,
        vector_recall_at_5=sum(1 for d in positives if d.vector_hit) / pos_total,
        hybrid_recall_at_5=sum(1 for d in positives if d.hybrid_hit) / pos_total,
        negative_rejection_rate=sum(1 for d in negatives if d.hybrid_rejected) / neg_total,
        details=details,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate RAG retrieval Recall@5 on sample SOP.")
    parser.add_argument(
        "--policy-path",
        type=Path,
        default=DEFAULT_POLICY_PATH,
        help="Path to the policy markdown file.",
    )
    parser.add_argument(
        "--real-embeddings",
        action="store_true",
        help="Use BAAI/bge-m3 via SentenceTransformer instead of FakeEmbeddingModel.",
    )
    args = parser.parse_args()

    embedder: EmbeddingModelAPI = (
        BgeM3EmbeddingModel() if args.real_embeddings else FakeEmbeddingModel()
    )
    report = run_evaluation(policy_path=args.policy_path, embedder=embedder)

    print(f"Policy chunks: {report.chunk_count}")
    print(f"Positive queries: {report.positive_count} | Negative queries: {report.negative_count}")
    print(f"BM25 Recall@5:   {report.bm25_recall_at_5:.2%}")
    print(f"Vector Recall@5: {report.vector_recall_at_5:.2%}")
    print(f"Hybrid Recall@5: {report.hybrid_recall_at_5:.2%}")
    print(f"Negative rejection rate: {report.negative_rejection_rate:.2%}")
    for detail in report.details:
        if detail.is_negative:
            status = "REJECTED" if detail.hybrid_rejected else "FALSE_POSITIVE"
            print(f"  [{detail.query_id}] negative -> {status}")
        else:
            print(
                f"  [{detail.query_id}] bm25={detail.bm25_hit} "
                f"vector={detail.vector_hit} hybrid={detail.hybrid_hit}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
