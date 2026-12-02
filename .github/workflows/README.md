# GitHub Actions — RAG Eval Gate

This workflow is the **lightweight** CI gate. The strict gate is local.

## Why two gates

The full pipeline requires:
- CUDA 13.4 + RTX 4050 GPU (BGE-M3 + BGE-reranker-v2-m3)
- ~2.2 GB of downloaded model weights
- DeepSeek API key (for generation)
- ~$0.01 per full eval run

None of this is available on GitHub-hosted runners (7 GB RAM, no GPU, no persistent cache).

## What runs on GitHub

`rag-eval.yml` runs a **smoke subset** on every PR and push to main:

| Step | Runs on GitHub | What it catches |
|---|---|---|
| Chunking | ✓ CPU | Broken chunker, empty chunks, JSONL corruption |
| Embed (BGE-small) | ✓ CPU | Broken embedder, Qdrant client breakage |
| Retrieval (dense + BM25 + RRF) | ✓ CPU | Fusion regression, golden set corruption |
| Recall@5 threshold (0.50) | ✓ | Gross retrieval failures |
| Generation | ✗ (needs API key) | — |
| Reranker | ✗ (needs GPU) | — |
| Judge calibration | ✗ (needs API key) | — |

Runs in ~5 minutes on GitHub's free tier.
**CI smoke mode (`CI_MODE=smoke`):** `eval/run_eval.py` removes the `RRF + Reranker` config from `CONFIGS` and instantiates the retriever with `use_reranker=False`. That cuts CPU runtime from ~15 min (reranker bottleneck) to ~3–4 min. The gate therefore checks only `dense`, `BM25`, and `RRF` — the reranker is a local-only metric. See ADR-015 for the trade-off.

The workflow also overrides the embedding model via `EMBED_MODEL=BAAI/bge-small-en-v1.5` and `EMBED_DIM=384`. BGE-M3 (1024-dim, 2.2 GB) is too slow and too large to download on a fresh CI runner; BGE-small (384-dim, 130 MB) is ~13× faster on CPU. Recall numbers are lower than local BGE-M3 — the threshold (0.50) reflects that.

## What runs locally (pre-push hook)

`eval/ci_gate.py --full` runs:
- Full retrieval eval (all 4 configs incl. reranker)
- Generation eval (15 questions, ~$0.005)
- Judge eval (faithfulness, abstention)

Blocks push if any metric below threshold. See `docs/ci-gate.md` for thresholds and design.

## Bypassing the local gate

For emergencies only:
```bash
git push --no-verify
```
This bypasses the pre-push hook. Use only when you've manually verified the change is safe and the CI failure is a known false positive.

## Why not self-hosted runner

A self-hosted runner (your laptop) would run the full pipeline on every PR. Trade-offs:
- Requires laptop to be online when PRs are pushed
- Laptop's `.env` (DeepSeek key) would need to be exposed to the runner process
- Qdrant data directory would need to be mounted or regenerated per run
- **Maintains the same failure mode as local gate** — the "strict" gate becomes "the developer's laptop must be on"

For a portfolio project, the local pre-push hook + GitHub smoke gate is the honest compromise: strict discipline locally, cheap regression detection in the cloud. Documented as ADR-012.