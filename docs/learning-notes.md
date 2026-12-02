Here's the full list, organized by category. Each item names the concept, what we used in this project, and the alternatives we rejected — so you can study the choice, not just the term.

---

## 1. Retrieval architecture

### Hybrid retrieval (dense + sparse)
**Used:** BGE-M3 dense vectors + `rank_bm25` sparse, running in parallel.
**Why:** Dense captures semantic similarity ("declare a dependency" → "create a dependable"); BM25 captures exact terms ("Depends", "HTTPException", "python-multipart"). Neither alone gets 0.958.
**Alternative rejected:** Dense-only (0.750 recall@5 — misses exact API names). BM25-only (0.333 — misses paraphrase).
**Study:** when each retriever wins, why hybrid beats either.

### Reciprocal Rank Fusion (RRF)
**Used:** `k=60`, fuses rank positions from dense + sparse.
**Why:** Dense scores (~0.73 cosine) and BM25 scores (~30 raw) are on incompatible scales. RRF ignores scores, uses only rank → no normalization needed.
**Alternative rejected:** Weighted score addition (requires per-corpus normalization; unstable). Learned fusion (needs training data; overkill at 15 questions).
**Study:** RRF formula, k parameter sensitivity, when score-fusion is better.

### Cross-encoder reranker
**Used:** `BAAI/bge-reranker-v2-m3`, top-20 → top-5, fp16 on GPU.
**Why:** Cross-encoder reads query + doc together (full attention), produces much sharper relevance than bi-encoder dot-product. Improved MRR from 0.468 → 0.561.
**Alternative rejected:** No reranker (cheaper but noisier top-1). Larger reranker (e.g. `bge-reranker-v2-gemma` — 4× slower, doesn't fit 6 GB).
**Cost:** 2.2 GB VRAM, ~500ms/query. And **it regressed q007** (multi-hop, dropped recall 1.00 → 0.50) — documented in `docs/failure-analysis.md` Story 1.
**Study:** bi-encoder vs cross-encoder, why cross-encoders can hurt recall on multi-hop.

### Deterministic chunk IDs
**Used:** `{source}_{version}_{path_hash}_{index}` — SHA1 of path + index.
**Why:** Same input → same IDs. Enables re-running chunking without invalidating the golden set's `supporting_chunk_ids`.
**Alternative rejected:** Random UUIDs (would break every eval on re-chunk). Position-only IDs (would break on reordering).
**Study:** content-addressable IDs, reproducibility in eval pipelines.

### Heading-aware chunking with atomic code blocks
**Used:** `tiktoken` cl100k_base, 400-token target, 40-token overlap, code fences never split.
**Why:** Code blocks split mid-block → syntax errors in retrieval results. Heading prefix embedded with chunk text → "Dependencies > First Steps" carries into embedding.
**Alternative rejected:** Fixed-size sliding window (breaks code, loses structure). LangChain `RecursiveCharacterTextSplitter` (abstracts away the same problem, less control).
**Known bug:** MkDocs tab syntax (`////`) breaks the parser — documented, froze v1 rather than ship a lossy fix.

---

## 2. Embeddings

### BGE-M3 (local, not API)
**Used:** `BAAI/bge-m3`, fp16 on RTX 4050, 1024-dim dense output, batch size 16.
**Why:** 63.5 MTEB, free, no rate limit, no SSL-download failure mode, fits 6 GB VRAM.
**Alternative rejected:** Cohere embed-v4 (65.2 MTEB, but 1,000 calls/month cap and API dependency). OpenAI `text-embedding-3-small` (~62 MTEB, paid, same API risk).
**Trade-off:** 1.7 MTEB points worse than Cohere, but zero operational friction.

### Environment-variable model override (`EMBED_MODEL`, `EMBED_DIM`)
**Used:** Same code, swap BGE-M3 (1024-dim, GPU) → BGE-small (384-dim, CPU) in CI.
**Why:** Full BGE-M3 on GitHub's CPU runners takes 48 min and times out.
**Alternative rejected:** Two separate codebases for local vs CI (drift risk). Skip CI embedding entirely (gate becomes useless).
**Study:** dimension-aware vector stores, how changing embedding models invalidates the entire index.

---

## 3. Vector database

### Qdrant, dual-mode (embedded + remote)
**Used:** `QdrantClient(path=...)` for local dev, `QdrantClient(url=...)` for Docker. Switched via `QDRANT_URL` env var.
**Why:** Embedded mode needs no Docker for eval scripts. Remote mode is required in production container.
**Alternative rejected:** Chroma (less mature filtering). FAISS (no server, no payload). pgvector (needs Postgres — extra service).
**Trade-off:** Embedded mode takes a file lock — one process at a time.
**Study:** Qdrant filter DSL, payload indexing, collection vs point ID design.

### Row-index as Qdrant point ID, `chunk_id` in payload
**Used:** Point ID = integer row (0..1422), `chunk_id` = string in payload.
**Why:** Qdrant IDs must be ints or UUIDs. Row index is simplest. String `chunk_id` in payload maps back to `chunks.jsonl`.
**Alternative rejected:** UUID v5 from chunk_id string (stable but more complexity for no gain).

---

## 4. Generation

### Citation-grounded generation with abstention
**Used:** DeepSeek `deepseek-chat`, system prompt enforces: (1) cite every claim with `[chunk_id]`, (2) abstain with `INSUFFICIENT_CONTEXT:` if chunks don't answer, (3) prefer question's version on conflict.
**Why:** Citation precision 1.000 (33/33 cited chunk_ids real). Abstention accuracy 1.000 (3/3 unanswerable refused).
**Alternative rejected:** Free-form generation (would hallucinate). Fine-tuning a small local model (Project 4's territory).
**Study:** citation grounding, abstention as a first-class metric, prompt injection via retrieved content (Project 3's scope).

### `INSUFFICIENT_CONTEXT:` as an explicit marker
**Used:** Not just "say you don't know" — a specific parseable token.
**Why:** Deterministic abstention detection (substring check, not LLM judge). No ambiguity in eval.
**Alternative rejected:** Asking the LLM judge "did it abstain?" (adds judge cost and calibration burden for a boolean).

### Version-aware retrieval
**Used:** Chunk metadata includes `version: "0.115.0" | "0.165.0" | "discussions"`. Prompt prefers question's version, else 0.165.0.
**Why:** Two doc snapshots create conflicting answers. Without version preference, retrieval returns whichever scores higher — unreliable.
**Study:** temporal RAG, versioned corpora, "which version is ground truth" as a design problem.

---

## 5. Evaluation methodology

### Golden set construction (15 questions, 3 types)
**Used:** 10 single-hop, 3 unanswerable, 2 multi-hop. Every question has `supporting_chunk_ids` verified against actual retrieval.
**Why:** Single-hop measures baseline; unanswerable measures abstention; multi-hop measures fusion quality.
**Alternative rejected:** Auto-generated questions (unverified). Only easy questions (no signal).

### Recall@5, Recall@10, MRR computed per config
**Used:** 4 configs × 12 answerable questions. **Recall@k** = fraction of supporting chunks in top-k (multi-hop scores 0, 0.5, or 1.0 — averaged). **MRR** = 1/rank of first supporting chunk.
**Why:** Recall@k measures "did we find it"; MRR measures "how high did we rank it." Reranker trades recall for MRR — must report both.
**Alternative rejected:** Precision@k (needs relevance labels for non-supporting chunks — we don't have them). NDCG (same reason).
**Study:** recall vs precision vs MRR vs NDCG, when each matters.

### Post-eval audit before trusting the eval
**Used:** 5 questions scored Recall@5 = 0. Audited each against top-10 retrieved. Found **4 were golden-set errors** (supporting_chunk_id pointed at fence-soup; answer was in an adjacent chunk), **1 was a chunking limitation**.
**Why:** "The system failed" and "my test failed" look identical. Must distinguish.
**This is the single strongest resume signal** — you didn't just build a system, you verified your verification.
**Study:** eval methodology, test-set auditing, "why did this fail?" as a first-class question.

### LLM-as-judge with Cohen's κ calibration
**Used:** DeepSeek judges each answer on faithfulness (yes/no) + correctness (correct/partial/wrong/skip). Calibrated against 5 human labels: faithfulness κ = 1.00 (trivial — no `no` samples), correctness κ = 0.44 (real disagreement — judge stricter than human on "partial" vs "correct").
**Why κ not raw agreement:** raw agreement inflates under class imbalance. κ accounts for chance agreement.
**Alternative rejected:** Human judge for all 15 (expensive, slow). No judge (no automated metric).
**Documented caveat:** "correctness 0.167" is a judge-calibration signal, not a system-quality claim.
**Study:** Cohen's κ, judge biases (length, position, family), position-bias swap tests.

### Position-bias swap test
**Used:** Reverse retrieved chunk order, re-judge, count verdict flips. Result: 0/5 flips.
**Why:** LLM judges can be sensitive to chunk order. Non-zero flip rate means the judge isn't reliable.
**Limitation documented:** we swapped chunk order, not A/B answer order (we have one answer per question). Stricter test deferred to Project 2.

---

## 6. Failure analysis discipline

### Structured failure replay
**Used:** Each of 4 failure stories has: symptom, trace evidence, root cause, fix candidate or decision to defer, cost of fixing.
**Why:** "It works" is the resume claim. "Here's exactly how it breaks, and here's the trace" is what an interviewer believes.
**Study:** postmortem writing, root-cause analysis, "5 whys" in production ML.

### Failure modes documented for RAG specifically
1. **Reranker top-k cut loses multi-hop evidence** — RRF finds 2 supporting chunks in top-5, reranker pushes one to rank 8. Recall drops 1.00 → 0.50.
2. **RRF fusion splits evidence** — q010's two evidence chunks never co-appear in top-10 across any config.
3. **Generation correctly abstains on retrieval failure** — q007 abstains because retrieval gave it the wrong chunks. This is *correct behavior* on wrong input.
4. **Golden-set error caught by the model** — the LLM read a `UPD:` correction in a discussion, contradicted the title, and exposed an error in our golden answer.

**Study:** the 3 categories of RAG failure (retrieval, fusion, generation), how to distinguish them.

---

## 7. Observability

### OpenTelemetry spans via Arize Phoenix
**Used:** `generate` root span with `retrieve` child span. Attributes: `chunk_ids.final`, `chunks.final`, `citations.count`, `abstained`, `answer.len`.
**Why Phoenix over Langfuse:** single Docker container vs 7-service stack. OTel-native. No auth. We used tracing as evidence, not as a dashboard.
**Alternative rejected:** Langfuse self-hosted (complex). Langfuse cloud (account + key for a non-deliverable feature). Plain OTel-to-stdout (no UI, no screenshots).
**Cost:** default OFF (`TRACING_ENABLED=1` opt-in). CI gate doesn't need Phoenix.

### Env-gated tracing
**Used:** `TRACING_ENABLED=1` env var. Default off.
**Why:** CI shouldn't require Phoenix. Routine evals shouldn't flood Phoenix with traces. Opt-in when debugging.

---

## 8. CI/CD

### Two-tier gate (local strict, GitHub coarse)
**Used:** Local pre-push hook runs `--retrieval-only` (~90s, GPU, full BGE-M3 + reranker). GitHub Actions runs CPU smoke (BGE-small + no reranker, ~3 min).
**Why:** Full pipeline on GitHub-hosted runner is impossible (no GPU, no API keys, 15-min timeout). Full pipeline on every push locally is too slow (~5 min with generation).
**Alternative rejected:** Self-hosted GitHub runner (laptop must be online). GitHub-only gate (can't run the real thing). Local-only gate (no remote signal).

### Threshold-based gating
**Used:** `eval/ci_thresholds.yaml` — RRF Recall@5 ≥ 0.85, RRF+Reranker MRR ≥ 0.50, faithfulness ≥ 0.85, abstention ≥ 0.85. Each threshold has a `delta` vs baseline.
**Why:** Thresholds in config, not code. Baseline vs threshold gap documented (0.958 vs 0.85 = +0.108 headroom → allows small regressions without false positives).
**Alternative rejected:** Exact-match gating (any regression blocks — too fragile). No thresholds (gate is meaningless).
**Study:** threshold calibration, false-positive vs false-negative tradeoff in CI gates.

### GitHub PAT `workflow` scope requirement
**Learned:** pushing to `.github/workflows/` requires the PAT to have `workflow` scope. Without it, the push is rejected with "refusing to allow a Personal Access Token to create or update workflow". This caused a push failure.

---

## 9. Deployment

### CPU-only Docker (deliberate, not accidental)
**Used:** `python:3.12-slim` base, CPU torch wheel, Docker Compose with `qdrant` + `api`. First boot ~22 min embed (with `OMP_NUM_THREADS=16`), subsequent queries 5–10s.
**Why not GPU Docker:** nvidia-container-toolkit install (~30 min), CUDA base image (~4 GB), repeated SSL failures on multi-GB wheel downloads. Project 5 is the GPU-serving project — GPU serving belongs there, not here.
**Alternative rejected:** GPU Docker (setup cost > benefit for a portfolio deployment).

### `OMP_NUM_THREADS` at Dockerfile ENV level
**Learned:** setting `OMP_NUM_THREADS=16` in `docker-compose.yml environment:` **did not reach PyTorch** — it must be set at the Dockerfile `ENV` level before Python starts. Fix: `ENV OMP_NUM_THREADS=16` in the Dockerfile.
**Impact:** CPU usage went from 10% → 750%+. Embed time 40 min → 22 min.
**This is a classic Docker+ML bug** worth remembering.

### Entrypoint-based self-bootstrap
**Used:** `docker/entrypoint.sh` waits for Qdrant health → chunks → embeds → exec uvicorn.
**Why:** first boot has no `chunks.jsonl` or `embeddings.npy` (both gitignored). Entrypoint creates them before serving.
**Trade-off:** 22 min first boot. Documented. Volume persistence fix written but not applied.

### `.env` loading — env-var first, file fallback
**Used:** `_load_env_key()` checks `os.environ` first (Docker passes `DEEPSEEK_API_KEY` via `env_file:`), falls back to `.env` (local dev).
**Why:** `.env` is gitignored, not in the Docker image (correctly — secrets shouldn't be baked into images). The env var is injected at runtime.
**Bug encountered:** original code read only `.env`, returned `RuntimeError: .env not found` in container. Fixed.

---

## 10. GPU / CUDA / environment (the painful parts)

### CUDA 13.4 in WSL2 with Windows driver passthrough
**Learned:** Windows exposes `libcuda.so` (driver) to WSL2, but **NOT** `libcudnn.so`, `libcublas.so`, `libcufft.so`, etc. (runtime libraries). Those must be installed **inside** WSL2 via the CUDA toolkit.

### pip vs wget for large CUDA wheels
**Learned:** pip's `--resume-retries` requires pip ≥ 24.1 AND server support. Both `download.pytorch.org` and `pypi.nvidia.com` failed mid-download on 400–500 MB wheels. `wget -c` + local `pip install` succeeded reliably.
**Alternative rejected:** `--trusted-host` / disable SSL (hides the problem, doesn't fix it).

### Ubuntu 26.04 CUDA repo (not WSL-Ubuntu repo)
**Learned:** the `wsl-ubuntu` CUDA repo is deprecated and doesn't carry CUDA 13.4+. Must use `ubuntu2604` repo. This alone cost ~1 hour of debugging.

### `torch.cuda.empty_cache()` in `close()` methods
**Learned:** WSL2 doesn't always release CUDA memory when a Python process exits. Repeated `--full` runs caused VRAM deadlock. Fix: explicit `torch.cuda.empty_cache()` + `torch.cuda.synchronize()` in `close()` of `Embedder`, `Reranker`, `Retriever`, `Generator`.

---

## 11. What you should be able to answer in an interview

If you can answer these, you know the project:

1. **Why RRF, not score addition?** — Incompatible score scales; RRF uses only rank, no normalization.
2. **Why is the reranker regressing q007?** — It pushes a chunk that verbatim-matches the query above a chunk that *combines* to answer the question. Cross-encoders are good at surface match, bad at multi-hop reasoning.
3. **Why is correctness κ = 0.44 but faithfulness κ = 1.00?** — Faithfulness had no variance (all 5 samples = yes) → κ trivially 1.0. Correctness had real disagreement (judge said "partial" where human said "correct") → κ = 0.44 reflects that.
4. **What happens if the golden set is wrong?** — Audit before trusting. Our first eval had 5 zero-recall questions; audit found 4 were golden-set errors, not retrieval failures.
5. **Why is CI two-tier?** — Full pipeline needs GPU + API keys, impossible on GitHub free runners. Local gate is strict; GitHub gate is coarse.
6. **Why does chunking freeze at v1 with a known bug?** — Fence-soup on tab-heavy docs. Attempting a fix regressed output from 21 blocks to 3. Reverted, documented, moved on. Better to ship a documented limitation than an undocumented regression.
7. **Why CPU Docker?** — Reproducibility without nvidia-container-toolkit. GPU serving is Project 5's scope.
8. **Why BGE-M3 over Cohere?** — 1.7 MTEB points worse, but zero API cost, zero rate limits, zero SSL failures during re-embed.
9. **Why Phoenix over Langfuse?** — 1 container vs 7. Tracing is evidence, not a dashboard.
10. **Why does the demo take 8.5 min on first query?** — Cold model load on CPU (embedder ~2 min, reranker ~5 min). Subsequent queries: 5–10 s.

---

## What you haven't used yet (for context)

- **No fine-tuning** — Project 4's scope (LoRA/QLoRA on a small model).
- **No vLLM / serving optimization** — Project 5's scope (KV cache, continuous batching, semantic cache).
- **No guardrails** (PII redaction, injection detection, rate limiting) — Project 3's scope.
- **No agent workflows** (plan/approve/execute, sandboxed tools, idempotency) — Project 2's scope.
- **No MCP server** — Project 2's scope.
- **No cross-encoder reranker fine-tuning** — not in the outline; would need labeled query-chunk relevance pairs you don't have.

---

## How to study this efficiently

**Don't read papers top-to-bottom.** Pick one item per day and answer:

1. What did we do and why? (from the above)
2. What did we reject and why? (from the above)
3. What would break if we swapped it for the alternative? (interviewer's favorite question)
4. Where is it in the code? (find the file, read 20 lines)

**Priority order** (by interview frequency):

1. RRF + hybrid retrieval (asked in 80% of RAG interviews)
2. Recall@k vs MRR vs NDCG (asked in 80%)
3. LLM-as-judge calibration with κ (asked in 60%)
4. Chunking trade-offs (asked in 60%)
5. Reranker trade-offs (asked in 50%)
6. Abstention (asked in 40%)
7. Multi-hop failure modes (asked in 40%)
8. Tracing / observability (asked in 30%)
9. Docker CPU vs GPU (asked in 20%)
10. CUDA / environment setup (rarely asked, but you'll hit it in every future project)