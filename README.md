# RAG-Eval-Loop

A production-grade hybrid RAG system over FastAPI documentation and GitHub Discussions, with an evaluation closed loop enforced as a CI gate.

**Status:** In development — Week 1 (corpus collection and specification complete)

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
    ├── Dense (embeddings + Qdrant)
    └── Sparse (BM25)
    ↓
[RRF Fusion] ── k=60
    ↓
[Cross-encoder Reranker] ── top 20 → top 5
    ↓
[Context Assembly] ── dedup, compress, cite
    ↓
[LLM Generation] ── citation + abstention
    ↓
[Output Validation] ── citations point to real chunks?
    ↓
Response + Trace (Langfuse/Phoenix)
```

## Evaluation Results

| Configuration | Recall@5 | Recall@10 | MRR |
|---|---|---|---|
| Dense only | TBD | TBD | TBD |
| BM25 only | TBD | TBD | TBD |
| Dense + BM25 RRF | TBD | TBD | TBD |
| RRF + Reranker | TBD | TBD | TBD |

**Generation metrics:** faithfulness TBD, answer correctness TBD, abstention accuracy TBD, citation precision TBD, Cohen's κ TBD.

## Trade-off

TBD — one concrete engineering trade-off with rationale and data. Planned candidate: post-reranker top-k of 5 vs 8 (latency cost vs faithfulness gain on multi-hop queries).

## Cost and Latency

| Metric | Value | Condition |
|---|---|---|
| p50 latency | TBD ms | single concurrency |
| p95 latency | TBD ms | single concurrency |
| Cost per query | $TBD | embedding + rerank + generation |

## Limitations

TBD — what this system cannot do and why.

## Failure Replays

Three failure cases with trace evidence and before/after metrics will go here. Planned:
- Multi-hop retrieval failure (reranker top-5 cut loses second evidence)
- Unanswerable version-mismatch question force-answered
- Chunking boundary cuts definition from default value

## Coding Agent Usage

TBD — what was delegated, what was hand-written, what mistakes the agent made, what guardrails were set.

## Resume Bullet

TBD — 3 lines, filled in at end of project.

## Repository

```
corpus/          source data (docs snapshots + discussions) — see corpus/README.md
golden_set/      hand-verified evaluation questions (75–100)
src/             retrieval, generation, and export code
eval/            evaluation scripts and metric computation
docker/          docker-compose and service configs
docs/            setup, architecture decisions, corpus samples
```

## Setup

See `docs/setup.md`.