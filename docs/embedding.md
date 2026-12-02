# Embedding + Indexing Pipeline

Design reference for `src/embed.py` and its supporting modules. Frozen as `embedding_v1` after the smoke test in §"Validation".

If you're changing embedding model, batch size, distance metric, or Qdrant backend, read this first.

---

## What it does

Converts `corpus/chunks.jsonl` (1,423 text chunks) into a searchable vector index:

1. **Encode** each chunk's `text` field with **BGE-M3** (local, GPU, fp16) → 1024-dim dense vector
2. **Save** vectors to `corpus/embeddings.npy` (float16, `[1423, 1024]`)
3. **Save** chunk IDs to `corpus/embedding_ids.json` (list, same row order as vectors)
4. **Index** into **Qdrant** (embedded on-disk) collection `fastapi_chunks` with payload metadata

Query time: encode the query with the same BGE-M3 model, search Qdrant, return chunk_ids + scores.

---

## Why BGE-M3

| Option | MTEB score | Cost | Latency | Verdict |
|---|---|---|---|---|
| **BGE-M3** (chosen) | 63.5 | $0 | 14s / 1423 chunks | Local, MIT license, fits 6GB GPU fp16 |
| Cohere embed-v4 | 65.2 | Free tier (1k calls/mo) | API round-trip | 1.7-point edge, but API quota risk on every re-chunk |
| OpenAI `text-embedding-3-small` | ~62 | $0.02/1M tokens (~$0.01) | API round-trip | Requires paid key; no upside over BGE-M3 |

**Decision:** BGE-M3. The 1.7-point gap vs Cohere is noise on FastAPI docs Q&A. Local means re-chunk experiments don't burn quota, and no SSL failure mode (which cost 3+ hours during setup).

MTEB Score: A score that tells you how good an embedding model is at understanding the meaning of text and finding related information.

MTEB (Massive Text Embedding Benchmark) is a benchmark suite that evaluates embedding models across multiple NLP tasks, including semantic search, clustering, classification, and retrieval.
---

## Module layout

| File | Responsibility |
|---|---|
| `src/config.py` | All constants: model name, batch size, paths, collection name, distance metric |
| `src/io_utils.py` | `load_chunks()`, `save_embeddings()`, `load_embeddings()`, `save_ids()`, `load_ids()` |
| `src/embedder.py` | `Embedder` class — lazy-loads BGE-M3 on first `encode()` call |
| `src/indexer.py` | `Indexer` class — Qdrant client, `reset()`, `upsert()`, `search()`, `count()` |
| `src/embed.py` | Entrypoint — orchestrates the four above with idempotency + `--force` flag |

**Why split:** `retrieve.py` and `run_eval.py` will both reuse `Embedder` (for query encoding) and `Indexer` (for search). A single `embed.py` would force those modules to either re-run the embed pipeline or import from a script with `if __name__ == "__main__"` logic. Splitting by responsibility avoids that.

---

## Configuration (`src/config.py`)

```python
MODEL_NAME = "BAAI/bge-m3"
EMBED_DIM = 1024
USE_FP16 = True
MAX_LENGTH = 512
BATCH_SIZE = 16

COLLECTION_NAME = "fastapi_chunks"
QDRANT_PATH = ROOT / "docker" / "qdrant_data"
UPSERT_BATCH = 100
```

---

## Qdrant mode

**Embedded on-disk** (`QdrantClient(path="docker/qdrant_data/")`). No Docker container, no network. Data persists across process restarts.

**Why not remote:** Docker Compose for Qdrant adds a dependency and a start step. For Project 1, embedded is sufficient. When Project 5 (not yet started) wraps this later, change `QdrantClient(path=...)` → `QdrantClient(url=...)` — one line, zero other code changes.

**Trade-off:** embedded mode holds a file lock — only one process can use the collection at a time. Fine for evaluation. Not fine for a live API. Documented as a Project 5 (not yet started) migration item.

---

## Point IDs

Qdrant requires integer or UUID point IDs. Chunk IDs are strings (`fastapi_01150_tutorial_dependencies_index__a2c6107d_0001`).

**Solution:** use row index (0..1422) as Qdrant ID, store `chunk_id` in payload. Retrieval returns payloads; caller maps `payload["chunk_id"]` back to `chunks.jsonl` for the full text.

**Why not UUID v5 from chunk_id:** stable across re-runs, but adds a UUID generation step with no functional benefit. Row-index is simpler.

---

## Idempotency

`src/embed.py` checks:

1. `corpus/embeddings.npy` exists
2. `corpus/embedding_ids.json` exists
3. `len(ids) == len(chunks)` AND `len(vectors) == len(chunks)`
4. Qdrant collection count == `len(chunks)`

If all four pass and `--force` is not set, skip everything. Otherwise rebuild.

**Use case:** tweak `retrieve.py`, rerun `embed.py` — skipped in ~2 seconds. Tweak `chunk.py`, rerun `embed.py` — automatically rebuilds (chunk count changes).

---

## Validation (smoke test evidence)

After the first successful run:

```
[embed] encoded 1423 chunks, dim=1024, dtype=float16
[embed] saved embeddings.npy and embedding_ids.json
[indexer] upserted 1423/1423
[embed] Qdrant collection 'fastapi_chunks' now has 1423 points
[embed] done in 51.3s
```

Query smoke test (`eval/query_smoke.py "How do you declare a dependency in FastAPI using Depends?"`):

| Rank | Score | Heading |
|---|---|---|
| 1 | 0.7303 | Dependencies > First Steps > Create a dependency, or "dependable" |
| 2 | 0.7293 | Dependencies > First Steps > Create a dependency, or "dependable" |
| 3 | 0.7195 | Classes as Dependencies > A `dict` from the previous example |
| 4 | 0.7149 | Sub-dependencies > First dependency "dependable" |
| 5 | 0.7134 | (OAuth2 scopes discussion) |

**Observation:** the score band is tight (0.73 → 0.71 across top-5). Dense-only retrieval cannot cleanly separate "correct" from "related" chunks. **This is the concrete justification for the BM25 + RRF + reranker layers** in `src/retrieve.py`. Dense-only is the baseline; the pipeline improves on it.

---

## Timing

| Stage | Time on RTX 4050 (6GB, fp16) |
|---|---|
| BGE-M3 load | ~2s |
| Encode 1,423 chunks (batch 16, max_length 512) | 14s |
| Save `.npy` + `.json` | <1s |
| Qdrant create + upsert (14 batches of 100) | 37s |
| **Total first run** | **51s** |
| Subsequent run (idempotency hit) | ~2s |

---

## Known limitations

1. **Fence-soup contamination:** v1 chunking (see `docs/chunking.md`) embeds tab-block fence markers as part of chunk text. Retrieval still works because the heading prefix carries the signal, but embedding quality on tab-heavy docs is degraded. Fix in `chunking_v2`.
2. **Single-process Qdrant:** embedded mode locks the data directory. Any concurrent read from another process fails. Fix by migrating to Qdrant container (Project 5 (not yet started)).
3. **No sparse embedding:** BGE-M3 supports sparse out-of-the-box, but v1 uses `rank_bm25` for sparse (matches the project outline). BGE-M3 sparse is available if BM25 proves insufficient.

---

## Reproduction

From a clean clone:

```bash
# 1. Ensure CUDA + torch cu134 (see docs/setup.md)
python3 -c "import torch; assert torch.cuda.is_available()"

# 2. Install deps
pip3 install --break-system-packages FlagEmbedding qdrant-client rank_bm25

# 3. Generate corpus (chunking, assumes corpus/fastapi-docs-* and corpus/discussions.jsonl exist)
python3 src/chunk.py

# 4. Embed + index
python3 src/embed.py

# 5. Smoke test
python3 eval/query_smoke.py "How do you declare a dependency in FastAPI using Depends?"
```

Expected: top-1 chunk_id contains `dependencies` in the heading, score > 0.70.

---

## What's next

`src/retrieve.py` — dense (Qdrant, already working) + sparse (`rank_bm25`) + RRF fusion (k=60) + `bge-reranker-v2-m3`. The tight 0.73→0.71 band above is the metric this layer is designed to fix.

## Retrieval smoke test (post-`src/retrieve.py`)

Ran `eval/retrieve_smoke.py` on three golden questions (q001 single-hop, q010 multi-hop, q004 unanswerable) against four configs.

**q001 — single-hop "How do you declare a dependency using Depends?"**

| Config | Top-1 chunk | Score |
|---|---|---|
| Dense-only | `dependencies_index_0004` ✓ correct | 0.73 |
| BM25 | `dependencies_index_0002` ✓ correct | 28.98 |
| RRF | `dependencies_index_0002` ✓ correct | 0.0315 |
| RRF + reranker | `oauth2_scopes_0003` ✗ **regression** | 0.97 |

**Observation:** the reranker *breaks* q001. `oauth2-scopes.md` discusses `Depends` extensively in prose; the cross-encoder scores it higher than the tutorial chunk that actually *teaches* `Depends()`. The correct chunk falls from rank 1 to rank 5. This is a genuine failure mode, to be measured and reported in the failure-analysis section.

**q010 — multi-hop "If a dependency raises HTTPException, does the path operation execute?"**

| Config | Correct chunk at top-5? |
|---|---|
| Dense-only | only 1 of 2 (release_notes) |
| BM25 | only 1 of 2 (handling_errors) |
| RRF | both, at #2, #3, #4 |
| RRF + reranker | both, at #1, #3, #4 ✓ best |

**Observation:** reranker *helps* on multi-hop — cross-chunk evidence becomes visible in top-4.

**q004 — unanswerable "global timeout for all dependencies"**

All configs return *something* — retrieval always returns top-k. This is expected; abstention lives in generation, not retrieval. q004 is a generation-layer test, not a retrieval-layer test.

**Conclusion:** reranker improves multi-hop, regresses single-hop on this corpus. Aggregate numbers from `eval/run_eval.py` will tell us whether the net effect is positive.

---

## See also

- `docs/chunking.md` — how chunks are produced
- `docs/decisions.md` — ADR log
- `docs/setup.md` — environment setup incl. CUDA
- `src/embed.py` — implementation