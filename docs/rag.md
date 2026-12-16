# Municipal RAG Knowledge Base

The RAG module provides approved municipal policies, standard operating procedures, and department routing guidelines with verifiable citations.

## Ingestion and versioning

- **Upload (`POST /api/v1/admin/policies`):** Admins upload PDF or DOCX files via `backend/app/support/rag/ingestion.py`. Files are validated and stored under `policies/` in file storage. Each upload creates a new `PolicyVersion` with `status="uploaded"` and `is_active=False` and enqueues an `index_policy_version` background job.
- **PDF splitting (`P7-T02`):** PDFs longer than 20 pages are split into <=20-page slices with `pypdf`, retaining the original 1-based page numbers before calling Sarvam Document AI Parse.
- **Chunking (`P7-T03`):** `backend/app/support/rag/chunking.py` splits extracted Markdown along headings and paragraphs (up to ~512 tokens with ~64-token same-section overlap), keeping Markdown tables intact where possible and recording `heading_path`, `section`, `page_start`, and `page_end`.
- **Activation (`P7-T07`):** Only fully `"indexed"` versions can be activated. Activation replaces any previously active version of the same `PolicyDocument` in a single database transaction.

## Hybrid search and fusion

- **Embeddings (`P7-T04`):** `backend/app/support/rag/embeddings.py` uses `BAAI/bge-m3` via `sentence-transformers` (recording `embedding_model` on each `PolicyVersion`), plus `FakeEmbeddingModel` for offline tests.
- **Vector store (`P7-T05`):** `backend/app/support/rag/vector_store.py` stores vectors in ChromaDB server mode (`AD-03`, cosine distance) keyed by PostgreSQL `PolicyChunk.id` and filtered by active `version_id`s.
- **BM25 (`P7-T06`):** `backend/app/support/rag/bm25.py` builds an in-memory `BM25Okapi` index over active `PolicyChunk` rows and rebuilds automatically when the active version set changes.
- **RRF (`P7-T08`):** `backend/app/support/rag/fusion.py` implements `reciprocal_rank_fusion` with `k = 60` and deterministic tie-breaking.
- **Retrieval (`P7-T09`):** `backend/app/support/rag/retriever.py` runs BM25 (top 20) and vector search (top 20), fuses via RRF, re-verifies active status in PostgreSQL, applies the relevance thresholds (`RAG_MIN_VECTOR_SIMILARITY`, `RAG_MIN_BM25_SCORE`), and distinguishes `"none_found"` from `"failed"` (e.g., unreachable ChromaDB server).

## Running it

ChromaDB runs as its own server. From `backend/`:

```powershell
uv run chroma run --path ../storage/chroma --host 127.0.0.1 --port 8001
```

The worker needs it to index, and the agents need it to search. The first use downloads BGE-M3 (about 2.3 GB). On a CPU, indexing a long policy takes several minutes; with more than one worker, raise `JOB_LOCK_SECONDS` so a long job is not claimed twice.

## Rules that protect results

- Citations name the page the passage is on. Word documents have no fixed pages, so their citations name the section only.
- A document with pages that could not be read is marked failed, never partly indexed.
- An Admin can withdraw an active version. Its passages stay readable for existing citations.
- Retrieval reports `failed` if an active version was indexed with another embedding model. Rebuild the index after changing `RAG_EMBEDDING_MODEL`.
- Keyword search keeps vowel marks inside Indian-language words, ignores English filler words, and uses Lucene's BM25 word weighting.

## Retrieval evaluation (`P7-T11`)

`uv run python tests/evaluation/retrieval/eval_retrieval.py --real-embeddings` (set `PYTHONPATH=.`), over the fictional SOP: 22 passages, 16 questions it answers and 4 it does not.

| Search | Recall@5 | Off-topic questions rejected |
|---|---|---|
| Keyword (BM25), 2026-12-16 | 16/16 | 4/4 (all score 0) |
| Vector (BGE-M3), 2026-12-16 | 16/16 | see hybrid |
| Hybrid (RRF), 2026-12-16 | 16/16 | 4/4 with the 0.47 threshold (1/4 with 0.25) |

Without `--real-embeddings` the vector and hybrid figures come from a hash-based test stand-in and say nothing about quality.

`RAG_MIN_VECTOR_SIMILARITY=0.47` comes from this run: the best matching passage scored at least 0.52 for every answerable question, and at most 0.435 for the off-topic ones. Every method found all 16 answers, so this small English set does not show that hybrid search beats either search alone. The threshold was chosen and checked on the same questions; check it again on the approved policy documents, including other languages.

## Vector index rebuild (`P7-T12`)

Run from `backend/`:

```powershell
uv run python scripts/rebuild_vector_index.py
```

PostgreSQL holds the source of truth for chunks and active versions; ChromaDB can be rebuilt from it at any time.
