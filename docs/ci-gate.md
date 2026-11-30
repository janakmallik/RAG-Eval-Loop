# CI Gate — Design Reference

Frozen as `ci-gate_v1` on 2026-11-30.

---

## Goal

Any PR that changes prompt, chunking, embedding model, retrieval parameters, or generation prompt must **not merge** if it degrades a metric below a threshold.

This is the "closed loop" from the README's problem statement: evaluation isn't a side process — it's a gate that blocks bad merges.

---

## Two gates

| Gate | Where | Speed | Cost | Catches |
|---|---|---|---|---|
| **Local pre-push hook** | developer machine | ~3 min | ~$0.01 | Any regression in retrieval, faithfulness, abstention |
| **GitHub Actions smoke** | GH free tier | ~5 min | $0 | Gross retrieval breakage, chunker corruption, golden-set errors |

Both must pass. Local gate can be bypassed with `git push --no-verify` in emergencies; GitHub gate cannot.

---

## Thresholds

Defined in `eval/ci_thresholds.yaml` — single source of truth.

| Metric | Threshold | Observed baseline | Headroom |
|---|---|---|---|
| RRF Recall@5 | **0.85** | 0.958 | +0.108 |
| RRF + Reranker MRR | **0.50** | 0.561 | +0.061 |
| Faithfulness | **0.85** | 1.000 | +0.150 |
| Abstention accuracy | **0.85** | 1.000 | +0.150 |

**Tightening policy:** after every 5 new golden questions added, re-run baseline, raise thresholds to `baseline − 0.05`. Never loosen without an ADR.

**Why thresholds are below baseline:** small regressions (1-2 questions failing) should not block PRs — they should be noticed but not gated. A regression big enough to hit the threshold is a **real regression** (multiple questions failing).

**Why citation_precision is NOT gated:** it's a hard metric — either every cited chunk_id is real (1.000) or at least one is hallucinated (0.97 for 33 citations). A single hallucination drops it below 1.000 but doesn't mean the system is broken. Report as observation, don't gate.

---

## Local pre-push hook

Installed at `.git/hooks/pre-push`. Runs `eval/ci_gate.py --full` before every push to `main` (not to feature branches, to save cost during iteration).

Setup (one-time per clone):
```bash
# Regenerate the hook if it goes missing
cp eval/pre-push-hook.sh .git/hooks/pre-push
chmod +x .git/hooks/pre-push
```

---

## GitHub workflow

`.github/workflows/rag-eval.yml` — runs on every PR and push to `main`.

Uses a **CPU-optimized smoke set**:
- BGE-small (130 MB) instead of BGE-M3 (2.2 GB)
- No reranker (CPU inference too slow for 5-minute budget)
- No generation (no API key on GitHub)

**Threshold on GitHub:** RRF Recall@5 ≥ 0.50 (conservative — BGE-small is ~15 points below BGE-M3 on the same set).

The GitHub gate is a **coarse** check. It catches:
- Broken chunker (`python src/chunk.py` fails)
- Empty corpus (`chunk.py` produces 0 chunks)
- Broken Qdrant client (embed.py fails)
- Completely broken retrieval (Recall@5 < 0.50, almost random)

It does **not** catch subtle regressions — those are the local gate's job.

---

## Why not self-hosted runner

Considered and rejected. Self-hosted runner means:

- The laptop must be online for every PR to be gated
- The DeepSeek API key would need to be exposed as a runner secret (scope creep)
- The Qdrant data directory would need to be either committed (gitignored, no) or regenerated on every run (3 min)
- Net effect: the "gate" runs on the developer's laptop, same as the local hook — the GitHub runner adds no value

**Decision:** two-tier gate — strict local, coarse remote. The remote gate is the resume-signal piece (it appears in the PR checks UI on GitHub); the local gate is the one that actually protects `main`.

---

## Failure modes of the gate itself

The gate is not immune to its own problems:

1. **Threshold drift** — as the golden set grows, the same model scores lower. If we forget to re-baseline, the gate becomes false-positive-prone. Mitigation: the tightening policy above.

2. **Golden-set edits masquerading as fixes** — if a PR changes a golden-set answer to match the system's current output, the gate passes but quality dropped. Mitigation: golden-set changes require a **separate PR** with manual verification of each change. CI cannot enforce this — it's a review discipline.

3. **Judge bias** — the judge's correctness score has κ=0.444 (see ADR-011). We gate on **faithfulness** (κ=1.0) and **abstention** (deterministic), not on correctness. Judge correctness is reported in the summary but not gated.

4. **Model version drift** — if DeepSeek updates `deepseek-chat` under us, the gate may pass on the new model but fail on the old one. Mitigation: pin the model name (`deepseek-chat` is a stable alias, but if it starts pointing to a new model, generation output changes). Faithfulness should remain high; abstention might shift. If both drop, the model changed.

---

## What's tested, what's not

| Tested | Not tested |
|---|---|
| Retrieval quality on 12 answerable questions | Retrieval on questions outside the golden set |
| Faithfulness on 15 generated answers | Faithfulness of out-of-distribution queries |
| Abstention on 3 unanswerable questions | Abstention on unanswerable questions not in the golden set |
| Chunker integrity | Chunker on corpus newer than v0.165.0 |
| Embedder integrity | Embedder on future BGE-M3 versions |

The golden set is 15 questions. It measures **direction**, not **absolute quality**. A system that passes the gate can still be wrong on unasked questions.

---

## What to add next

- **Expand golden set to 75-100** — 5× more questions, sharper thresholds
- **Add a smoke set of 10 questions** — cheaper to run, still catches regressions
- **Add generator-prompt regression test** — if the prompt changes, faithfulness should not drop
- **Add an injection test** — verify that a chunk containing "ignore previous instructions" does not affect the generated answer (Project 3 territory)

---

## See also

- `eval/ci_gate.py` — the local gate implementation
- `eval/ci_thresholds.yaml` — the thresholds
- `.github/workflows/rag-eval.yml` — the GitHub workflow
- `docs/decisions.md` — ADR-012 (two-tier CI gate)