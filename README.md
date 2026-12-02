# RAG-Eval-Loop

[![RAG Eval Gate](https://github.com/janakmallik/RAG-Eval-Loop/actions/workflows/rag-eval.yml/badge.svg)](https://github.com/janakmallik/RAG-Eval-Loop/actions/workflows/rag-eval.yml)

A production-grade hybrid RAG system over FastAPI documentation and GitHub Discussions, with an evaluation closed loop enforced as a CI gate.

**Status:** In development — Week 1. Corpus, chunking, embedding, and retrieval stages complete. Evaluation harness next.

---

## Problem

Most RAG systems answer questions. Few can tell you *when they will answer wrong*, or block a change that makes them worse. This project builds a retrieval-augmented system where every claim is citation-grounded, every regression is measured, and every bad merge is blocked before it lands.

## Architecture

```
User Query
    ↓
[Query Rewriting] ── (optional, on low confidence)
    ↓
[Parallel Retrieval]
    ├── Dense (BGE-M3 + Qdrant)
    └── Sparse (BM25, rank_bm25)
    ↓
[RRF Fusion] ── k=60
    ↓
[Cross-encoder Reranker] ── bge-reranker-v2-m3, top 20 → top 5
    ↓
[Context Assembly] ── dedup, compress, cite
    ↓
[LLM Generation] ── citation + abstention
    ↓
[Output Validation] ── citations point to real chunks?
    ↓
Response + Trace (Langfuse/Phoenix)
```

**Fully local stack:** BGE-M3 embeddings, rank_bm25 sparse, BGE-reranker-v2-m3 — no API keys, no rate limits, ~2.3 GB VRAM on RTX 4050 (6 GB).

## Corpus

| Source | Records | Version |
|---|---|---|
| FastAPI docs (v0.115.0) | 144 markdown files | Historical snapshot |
| FastAPI docs (v0.165.0) | 159 markdown files | Latest, as of 2026-11-27 |
| GitHub Discussions (Questions, answered) | 514 entries | 2024-09-02 → 2026-11-22 |

**Chunked into 1,423 retrieval-ready chunks** with deterministic IDs, atomic code blocks, heading prefixes, and version metadata. See `docs/chunking.md` for the pipeline and `docs/chunking.md#known-gaps` for a documented limitation with tab-block prose loss.

## Evaluation

### Retrieval (15-question golden set, 12 answerable)

| Configuration | Recall@5 | Recall@10 | MRR |
|---|---|---|---|
| Dense only (BGE-M3) | 0.750 | 0.958 | 0.618 |
| BM25 only | 0.333 | 0.500 | 0.248 |
| Dense + BM25 RRF | **0.958** | **0.958** | 0.468 |
| RRF + Reranker | 0.917 | 0.958 | **0.561** |

**Golden set:** 15 hand-verified questions — 10 single-hop, 3 unanswerable, 2 multi-hop. Full details in `docs/golden-set.md`. Unanswerable questions are excluded from retrieval metrics (they test the generation layer's abstention).

**Reading the table:**
- **RRF alone leads on Recall@5** (0.958). The hybrid fusion captures both the semantic signal from BGE-M3 and the exact-term signal from BM25. Dense-only misses on q001 and q014 because BGE-M3 doesn't prioritize exact API names; BM25 catches those; RRF fuses both.
- **RRF + reranker wins on MRR** (0.561 vs 0.468). The cross-encoder ranks the top result more accurately.
- **The reranker *regresses* Recall@5** (0.917 vs 0.958) because it pushes the second evidence chunk of **q007** outside top-5 — the classic multi-hop failure mode from Project 1 outline §6 Case 1. This is **Failure Story #1**, documented with before/after evidence in `docs/failure-analysis.md` (planned).

**Per-question observations:**
- q007 (multi-hop, invalid Pydantic input → 422): RRF retrieves both supporting chunks in top-5; reranker keeps only 1. Root cause: cross-encoder scores chunks that surface-match "Pydantic / validation / 422" higher than chunks that combine to answer the question.
- q010 (multi-hop, HTTPException from dependency): 0.50 across all configs except dense-only (0.00 at top-5). Both evidence chunks exist in the corpus, but RRF splits them across top-5 / top-10. Second multi-hop failure for the failure-analysis section.

### Generation (15 questions, DeepSeek `deepseek-chat`, temperature 0.0)

| Metric | Value |
|---|---|
| Faithfulness | **1.000** (15/15 judged faithful) |
| Answer correctness (strict LLM judge) | **0.167 correct · 0.667 partial · 0.167 wrong** (n=12 answerable) |
| Abstention accuracy | **1.000** (3/3 unanswerable abstained) |
| Citation precision | **1.000** (33/33 cited chunk_ids were in the retrieved set) |
| Cohen's κ — faithfulness | **1.000** (n=5 human labels, trivially perfect — no `no` cases sampled) |
| Cohen's κ — correctness | **0.444** (n=5 human labels, indicative only) |
| Position flip rate | **0.000** (n=5, chunk-order reversal did not flip any verdict) |

**Honest note on correctness:** the LLM judge is stricter than human labels — it marked q001, q002, q005, q008, q009 as "partial" where a human reading the same answer calls them "correct." κ=0.444 reflects this disagreement. Correctness numbers should be treated as a lower bound. Human review of all 15 (planned) will produce a more accurate number. **Do not trust the "0.167 correct" figure as a system quality claim — it is a judge calibration signal.**

## Trade-off

**Local embeddings (BGE-M3) over Cohere embed-v4.** BGE-M3 scores 63.5 MTEB vs Cohere's 65.2 — a 1.7-point deficit. In exchange: zero API cost, zero rate limits, zero SSL-download failures during re-embedding, ~14s to re-embed 1,423 chunks on a 6 GB GPU. On FastAPI documentation Q&A, the 1.7-point gap is noise; the operational simplicity is not.

## Cost and Latency

| Metric | Value | Condition |
|---|---|---|
| Embedding (1,423 chunks) | 14 s, $0 | RTX 4050, fp16, batch 16 |
| Full index build | 51 s, $0 | Includes Qdrant upsert |
| Query embedding | ~120 ms, $0 | Single query, GPU |
| Dense retrieval | <20 ms | Qdrant embedded on-disk |
| Full pipeline (query → top-5) | TBD ms | After `eval/run_eval.py` |
| Cost per query | $0 | Local models, local index |

**No API cost at any stage.** Generation cost (LLM API) will be measured when the generation layer is built.

## Limitations

1. **Chunking v1 loses prose in tab-block-heavy docs.** FastAPI documentation uses MkDocs tab syntax (`//// tab | Python 3.9+`) that the regex parser cannot fully handle. Prose between tab fences is merged with fence markers. Retrieval still works because the heading prefix carries signal, but recall on tab-heavy docs is lower than on prose-only docs. Fix deferred to chunking v2 (`markdown-it-py` + MkDocs plugins). See `docs/chunking.md`.
2. **Golden set is 15 questions.** Enough to measure direction, not enough to detect small deltas. Expansion to 75–100 planned before CI gate thresholds are calibrated.
3. **Reranker regresses single-hop queries** (documented above, q001). Multi-hop benefits. Aggregate trade-off will be measured by `eval/run_eval.py`.
4. **Qdrant is embedded on-disk** — single-process, not production-grade. Migration to Docker Qdrant container planned for Project 5 (High-Performance Inference Gateway).
5. **No citation-grounded generation yet.** Retrieval pipeline returns chunks; the LLM layer that consumes them with citation + abstention instructions is not built.

## Deployment

```bash
docker compose up
```

Starts two containers: `qdrant` (vector store) + `api` (FastAPI service). First boot chunks the corpus, embeds 1,423 chunks on CPU (~22 min at 16 threads, ~40 min single-threaded), indexes into Qdrant, then serves on `:8000`.

**Endpoints:**
- `GET /health` — service status, Qdrant point count
- `POST /query` — `{"q": "..."}` → answer with citations, abstention flag, timings

**Verified end-to-end:** `/health` returns 200 with `qdrant_points: 1423`; `/query` returns a grounded answer with 3 citations traceable to retrieved chunks. First query ~8.5 min (cold model load on CPU), subsequent queries ~5–10 s.

**CPU-only Docker image** (~700 MB). The deployable service is ~50× slower than local GPU for the initial embed, but requires no nvidia-container-toolkit and no CUDA base image. GPU serving is Project 5's scope. Full design and known limitations in `docs/deployment.md` and ADR-014.

## Observability

Every retrieval + generation call emits an OpenTelemetry span, captured by a self-hosted **Arize Phoenix** instance. Tracing is env-gated (`TRACING_ENABLED=1`, default off) so the CI gate and routine evals don't require Phoenix running.

**What's traced:**

| Span | Attributes |
|---|---|
| `retrieve` | query, k_final, rerank, dense/sparse/fused/final chunk counts, final chunk_ids |
| `generate` | query, k_chunks, chunks.count, citations.count, abstained, answer.len |

**Sample trace:** `docs/traces/trace-example.json` — a real captured trace showing a `generate` root span with a nested `retrieve` child span.

**Reproduce:**

```bash
# Start Phoenix (single container)
docker run -d --name phoenix -p 6006:6006 -p 4317:4317 \
  -e PHOENIX_ENABLE_AUTH=false arizephoenix/phoenix:latest

# Run with tracing enabled
TRACING_ENABLED=1 python3 src/generate.py "How do you declare a dependency?"

# Open UI
open http://localhost:6006
```

Full design in `docs/tracing.md` and ADR-013.

## CI Gate

Two-tier gate. Both must pass. Full pipeline (generation + judge) available on demand.

| Gate | Trigger | Runtime | Cost | Catches |
|---|---|---|---|---|
| **Local pre-push hook** | Every push to `main` | ~90s | $0 | Retrieval regressions (RRF Recall@5, RRF+Reranker MRR) |
| **GitHub Actions smoke** | Every PR + push to main | ~5 min | $0 | Chunker breakage, corpus corruption, gross retrieval failure |
| **Full eval** (manual) | `python3 eval/ci_gate.py --full` | ~5 min | ~$0.01 | Retrieval + faithfulness + abstention |

**Thresholds** (from `eval/ci_thresholds.yaml`):

| Metric | Threshold | Baseline | Headroom |
|---|---|---|---|
| RRF Recall@5 | **0.85** | 0.958 | +0.108 |
| RRF+Reranker MRR | **0.50** | 0.561 | +0.061 |
| Faithfulness | **0.85** | 1.000 | +0.150 |
| Abstention accuracy | **0.85** | 1.000 | +0.150 |

**Bypass:** `git push --no-verify` skips the local hook. Only for known-transient failures — the gate has caught real regressions and the discipline matters.

**Why two tiers:** the full pipeline requires CUDA 13.4 + RTX 4050 GPU + ~2.2 GB VRAM + DeepSeek API key. GitHub-hosted runners have 7 GB RAM, no GPU, no API keys. The local gate runs the real thing; the GitHub gate runs a CPU-optimized smoke (BGE-small instead of BGE-M3, no reranker) that catches "the PR breaks the code path" without needing the full environment.

**Token scope note:** pushing to `.github/workflows/` requires the PAT to have `workflow` scope. See `docs/setup.md` §"GitHub PAT scopes".

Full design in `docs/ci-gate.md` and ADR-012.

## Failure Replays

Three failure cases with trace evidence and before/after metrics will go here. Two are already in progress:

1. **Reranker single-hop regression** — reranker pushes correct chunk from rank 1 to rank 5 because `oauth2-scopes` mentions `Depends` heavily. Fix candidates: heading-match boost, source-type prior. Measured in `eval/retrieve_smoke.py`.
2. **Chunking tab-block prose loss** — attempted regex fix regressed output from 21 blocks to 3, reverted. Documented in `docs/chunking.md` and ADR-008.
3. **Unanswerable force-answer (version mismatch)** — planned; will be tested at generation layer.

## Coding Agent Usage

**Tools used:** Claude Code (primary), Cursor (occasional).

**What was delegated:**
- Corpus export script (`src/export_discussions.py`) — GraphQL pagination, batch handling, JSONL output
- Initial chunking skeleton (`src/chunk.py`) — first version of the markdown parser
- BM25 / RRF / reranker module scaffolds — class structure, method signatures
- Doc drafts — `docs/chunking.md`, `docs/embedding.md`, `docs/golden-set.md`

**What was hand-written:**
- Chunking invariant design (atomic code blocks, deterministic IDs, overlap rules)
- Golden-set construction rules and verification workflow
- All failure-analysis reasoning
- Evaluation methodology (metric definitions, multi-hop scoring)
- ADR decisions (ADR-008 freeze on chunking v1, ADR-009 local-only stack)

**Agent mistakes:**
- **Chunking patch regression (2026-11-28).** Four patches applied together (relax fence regex, drop empty fences, strip admonitions, strip anchors) regressed block output from 21 to 3 on `tutorial/dependencies/index.md`. Cause: applying patches without single-file verification between each. Reverted. Lesson recorded: one patch, one verification, before touching anything else.
- **CUDA wheel chase (2026-11-29).** Initial install instructions assumed `pip install torch` would succeed; mid-stream SSL failures on 400–500 MB NVIDIA wheels forced a switch to manual `wget -c` + local install for each wheel. Cause: assumed pip retries handle resume; they don't reliably. Fixed by switching to manual downloads and eventually `apt install cuda-toolkit`.

**Guardrails set:**
- No credentials or API keys ever written to disk; pasted per-command
- All evaluation questions must be human-verified (`verified: true` field); no auto-generated golden set accepted
- Chunk IDs deterministic — any change to chunking requires a new version tag and a comparison script before adoption
- All retrieval configs evaluated together (`eval/run_eval.py`) — no cherry-picked single config results
- Prompt engineering and evaluation judgments done by human, not agent

## Resume Bullet

> **Hybrid RAG with Evaluation Gate** — Built a fully local retrieval system (BGE-M3 dense + BM25 sparse + RRF + BGE-reranker-v2-m3) over 1,423 chunks from FastAPI docs and 514 GitHub Discussions, with deterministic chunk IDs and version metadata.
> Designed a 15-question golden set (10 answerable, 3 unanswerable, 2 multi-hop) with a per-question verification workflow; documented a reranker regression on single-hop queries as a measurable failure mode rather than hiding it.
> Built the full pipeline in modular Python (embedder / indexer / bm25 / reranker / rrf / retrieve) on a 6 GB GPU, $0 inference cost; evaluation harness for Recall@5/@10/MRR across 4 retrieval configurations next, followed by CI gate calibration.

## Repository

```
corpus/          source data (docs snapshots + discussions), chunking config
golden_set/      hand-verified evaluation questions (15 now, 75–100 planned)
src/             chunking, embedding, indexing, retrieval modules
  config.py      constants
  io_utils.py    chunks/embeddings I/O
  embedder.py    BGE-M3 wrapper
  indexer.py     Qdrant wrapper (embedded on-disk)
  bm25.py        BM25 sparse index
  reranker.py    BGE-reranker-v2-m3 wrapper
  rrf.py         reciprocal rank fusion
  retrieve.py    hybrid retrieval orchestrator
  embed.py       entrypoint: embed + index
  chunk.py       entrypoint: chunk raw corpus
eval/            evaluation scripts (smoke tests, upcoming run_eval.py)
docker/          docker-compose and service configs (Qdrant container: Project 5)
docs/            setup, chunking, embedding, golden-set, decisions, corpus-samples
```

## Setup

See `docs/setup.md` for environment setup, including CUDA 13.4 installation on WSL2.

**Quick start:**

```bash
# 1. Environment (see docs/setup.md for full instructions)
python3 -c "import torch; assert torch.cuda.is_available()"

# 2. Generate corpus (assumes corpus/fastapi-docs-* and corpus/discussions.jsonl exist)
python3 src/chunk.py

# 3. Embed + index (14s encode + 37s index on RTX 4050)
python3 src/embed.py

# 4. Smoke test retrieval
python3 eval/query_smoke.py "How do you declare a dependency in FastAPI using Depends?"

# 5. Run retrieval smoke test (4 configs × 3 questions)
python3 eval/retrieve_smoke.py
```

Expected: top-1 result for the smoke-test query is a `tutorial/dependencies` chunk with heading containing `Dependencies`, score > 0.70.