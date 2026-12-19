# Municipal RAG Knowledge Base

The RAG module provides approved municipal policies, standard operating procedures, and department routing guidelines with verifiable citations.

## Ingestion and versioning

- **Upload (`POST /api/v1/admin/policies`):** Admins upload PDF or DOCX files via `backend/app/support/rag/ingestion.py`. Files are validated and stored under `policies/` in file storage. Each upload creates a new `PolicyVersion` with `status="uploaded"` and `is_active=False` and enqueues an `index_policy_version` background job.
- **PDF splitting (`P7-T02`):** PDFs longer than 20 pages are split into <=20-page slices with `pypdf`, retaining the original 1-based page numbers before calling Sarvam Document AI Parse.
- **Reading only some pages:** `index_policy_version(..., include_pages=[...])` sends only the listed 1-based pages to Sarvam, keeps their original numbers, chunks each run of adjacent pages on its own (so a citation never spans pages that were skipped) and removes the photo descriptions Sarvam writes under pictures. The page list is not stored: **an Admin "reindex" reads every page**, so for a document indexed this way, re-run the script below instead. Storing the selection would need a database change, which is not approved.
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

## Official Coimbatore documents

The real documents are in `sample-data/policies/`; `official_documents.json` lists, for each one, the pages that are indexed and why the rest are left out. Run from `backend/` (ChromaDB must be running):

```powershell
uv run python scripts/index_official_policies.py index      # reads only the listed pages (spends Sarvam credit)
uv run python scripts/index_official_policies.py status
uv run python scripts/index_official_policies.py activate   # also withdraws the fictional sample SOP
uv run python tests/evaluation/retrieval/eval_official.py   # 20 answerable + 4 unanswerable questions
```

- **Citizen's Charter** (second edition, undated, 19 of 55 pages): service times for water, sewerage, waste, roads and street lights, plus who to contact. **Complete Streets Policy 2026** (6 of 70 pages): maintenance duties and repair time limits.
- **Parking Policy is not indexed:** the system has no parking category.
- The two documents disagree: the Charter gives 10 days to fill a pothole, Complete Streets gives 2 days. Both are cited as written.
- Charter times are the corporation's own commitments. They are never used as SLA deadlines (PC-06 is still open).
- Escalation tables name officials and phone numbers; these are public in the source, but are part of the privacy decision PC-16.
- Priority, severity, urgency and closure rules are not in these documents. They stay in code and sample-flagged configuration.

### Result on the official documents (2026-12-18)

Both documents are active (Charter 20 chunks, Complete Streets 7); the fictional SOP is withdrawn.
`tests/evaluation/retrieval/eval_official.py`, 24 hand-labelled questions:

- **Recall@5: 20 of 20** answerable questions had the right page and the right figure in the top 5.
- **Unanswerable questions correctly refused: 0 of 4** (helmet fine, tree cutting, property tax penalty, phone tower). All four returned unrelated passages instead of "none found".
- **Fix applied (2026-12-18):** a passage is now kept only when its vector similarity is at least 0.47 **and** its BM25 score is at least 0.5. Before, either was enough, and everyday words shared with an unrelated question let unrelated passages through. The two floors themselves are unchanged.
- **After the fix**, on 35 answerable and 40 unanswerable questions (`eval_official.py`): **Recall@5 34 of 35**, **unanswerable refused 21 of 40**. The missed answer is a sewage-overflow question worded unlike the Charter's "blockage / leakage of drainage".
- **Known limit:** the other 19 unanswerable questions still return a passage. Municipal-sounding questions (a water bill refund, tree cutting, building approval) score as high as real ones, because these scores measure similar wording, not whether the policy answers. Any floor strict enough to refuse most of them loses about a third of the real answers, so the floors were not raised.
- **Planned, not built:** a reranker (a BGE reranker model, same family as BGE-M3, run locally) to judge the question and passage together. It needs approval, and should be adopted only if it beats these numbers on the same questions.
- **Until then**, the Department and Resolution agents must not treat a returned passage as proof that the policy covers the question; staff review is the backstop.
