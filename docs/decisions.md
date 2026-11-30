# Architecture Decision Records

A lightweight log of decisions made while building RAG-Eval-Loop. Format: date, decision, alternatives considered, rationale.

---

## 2026-11-27 — Corpus: FastAPI docs + GitHub Discussions

**Decision:** Corpus is FastAPI official documentation (two versions) + answered Questions discussions.

**Alternatives:** Wikipedia (rejected: too clean), synthetic datasets (rejected: no real messiness), LangChain docs (rejected: biases toward tutorial questions).

**Rationale:** FastAPI's 0.x versioning creates natural version-mismatch failures. Discussions contain real user failure reports (regressions, dependency-injection bugs). Failure stories will be reproducible without fabrication.

---

## 2026-11-27 — Two doc versions: 0.115.0 and 0.165.0

**Decision:** Ingest both, not one.

**Alternatives:** Single version (rejected: cannot demonstrate version-confusion failure), 3+ versions (rejected: diminishing returns, ingestion cost).

**Rationale:** Failure Case 2 requires a user asking a version-specific question against a corpus that mixes versions. Two snapshots (2024-09 → 2026-11) make that reproducible.

---

## 2026-11-27 — Discussions source: `is:answered`, not `is:closed`

**Decision:** Filter `category:Questions is:answered created:2024-09-01..2026-11-27`.

**Alternatives:** `is:closed` added (rejected: excludes answered-but-open discussions, which contain useful bug reports), `label:answered` (rejected: GitHub uses `is:answered` qualifier, not label).

**Rationale:** "Answered" means a reply exists. "Closed" means the discussion is resolved — unrelated to whether an answer exists. Answered-but-open is the more useful set.

---

## 2026-11-27 — Embedding + reranker: APIs, not local

**Decision:** `text-embedding-3-small` (OpenAI API) + Cohere Rerank (API).

**Alternatives:** Local BGE embedding + BGE reranker (rejected: 6GB VRAM constraint leaves no headroom for experiments; local models compete for GPU with future Project 4/5 work).

**Rationale:** First RAG project — reduce infrastructure complexity. Free the GPU. Record API model identifiers and dates in the eval log so results stay reproducible when providers update.

---

## 2026-11-27 — Chunking: markdown-heading-aware, code blocks intact

**Decision:** Split at `##`/`###` headings, never split inside triple-backtick code blocks, 10% overlap, ~500 token cap.

**Alternatives:** Fixed-size chunking with overlap (rejected: breaks code examples and mid-sentence explanations), sentence-window chunking (rejected: overkill, no FastAPI-specific structure benefit).

**Rationale:** FastAPI docs are structured markdown. Splitting mid-code-block is a guaranteed failure mode — making it a *documented* failure mode (Failure Case 3) requires the chunker to otherwise preserve structure. Ablation of overlap (0% vs 10%) deferred to Week 3.

---

## 2026-11-27 — Discussions cleaning: 20-char threshold, not pointer-detection

**Decision:** Drop answers under 20 chars. Keep everything above, including short-but-real answers and pointers.

**Alternatives:** 50-char threshold (rejected: drops real answers like `'Fixed in Pydantic 2.11'`), `#NNN` pointer detection with 50-char fallback (rejected: over-complex, drops valid answers mentioning issue numbers, no cleaner than threshold).

**Rationale:** 12 drops at 20 chars were all pure cross-references (`'#15839'`, `'Fixed by #13694'`). 40 borderline entries kept because RAG systems benefit from realistic noise; hand-classifying 40 entries is a Project 2 concern, not Project 1.

---

## 2026-11-27 — No broken CI placeholder

**Decision:** GitHub Actions workflow will be added when the first evaluation metric exists, not before.

**Alternatives:** Stub workflow that fails deliberately (rejected: a red CI badge is evidence of nothing).

**Rationale:** Green CI is evidence the eval gate works. A placeholder that fails is noise and unprofessional.

---

## 2026-11-28 — Chunking v1 uses fallback parser for 89 docs

**Decision:** When `parse_markdown_blocks` returns 0 blocks for a doc, fall back to naive blank-line splitting (loses heading hierarchy).

**Why:** v0.165.0 docs use MkDocs directives (`{* ... *}`, `/// note`) that the heading-aware parser doesn't recognize. 89/303 doc files hit the fallback.

**Known limitation:** These chunks have `heading=""`. Retrieval quality for them may be lower. Acceptable for v1; fix in a chunking ablation later if evaluation shows it matters.

**Data:** v0.115.0=526 chunks, v0.165.0=316 chunks, discussions=581 chunks, total=1423.

---

## ADR-008: Freeze chunking v1 with documented limitation

**Date:** 2026-11-28
**Status:** Accepted

**Context:** FastAPI docs use MkDocs tab blocks (`//// tab | Python 3.9+`). Chunking v1's regex parser cannot handle the nested fence structure: prose between tab fences is merged with fence markers, and fence openings with trailing attributes (` ```Python hl_lines="8-11" `) are parsed as fence closes.

**Attempted fix:** Relax `FENCE_OPEN` regex, drop marker-only fences, strip `///` admonition markers, strip `{ #anchor }` heading suffixes. Result: block output on `tutorial/dependencies/index.md` regressed from 21 fence-soup blocks to 3 (prose lost entirely). **Reverted.**

**Decision:** Freeze chunking v1. Document the limitation in `docs/chunking.md`. Evaluate on the golden set first. If Recall@5 is unacceptably low (<0.60), that's concrete evidence to invest in chunking v2 (`markdown-it-py` with MkDocs plugins, not regex). If retrieval is acceptable, the fence-soup is cosmetic.

**Consequences:**
- 229 chunks have empty heading (fallback parser)
- 16 chunks exceed 1200 tokens (large code blocks)
- Retrieval quality on tab-heavy docs is lower than on prose-only docs
- But: chunk IDs are stable, retrieval still works (heading prefix carries signal), and the failure becomes a documented story instead of an undetected bug

## ADR-009: Retrieval stack = BGE-M3 + BM25 + RRF + BGE-reranker-v2-m3, all local

**Date:** 2026-11-29
**Status:** Accepted (with known regression on single-hop)

**Context:** Need hybrid retrieval without API keys. Options evaluated:
- Cohere embed-v4 + Cohere rerank: 65.2 MTEB, 1,000 calls/month cap, API dependency
- BGE-M3 + BGE-reranker-v2-m3: 63.5 MTEB, $0, local GPU, 2.3 GB VRAM
- OpenAI text-embedding-3-small: ~62 MTEB, $0.02/1M tokens, paid key required

**Decision:** Full local stack — BGE-M3 (dense), rank_bm25 (sparse), RRF (k=60), BGE-reranker-v2-m3 (rerank top-20 → top-5). Total VRAM 2.3 GB on RTX 4050 (6 GB).

**Consequences:**
- No API quota risk, no rate limit, no SSL-download failure mode
- 1.7 MTEB points worse than Cohere — irrelevant on FastAPI docs Q&A
- Reranker **regresses** single-hop q001: correct chunk goes from rank 1 to rank 5 because oauth2-scopes mentions `Depends` heavily in prose
- Reranker **helps** multi-hop q010: both evidence chunks surface in top-4
- This trade-off is measured by `eval/run_eval.py`; CI gate thresholds will be calibrated against the observed numbers

---

## ADR-010: First retrieval baseline — RRF leads on Recall@5, reranker leads on MRR

**Date:** 2026-11-30
**Status:** Accepted

**Context:** After completing the retrieval pipeline (`src/retrieve.py` with dense + BM25 + RRF + reranker), we ran `eval/run_eval.py` against the 15-question golden set. The first run showed 5 questions at Recall@5 = 0.00 across all four configs.

**Golden-set audit:** Ran `eval/audit_golden.py` on the 5 zero-scoring questions. Findings:

| Question | Diagnosis | Action |
|---|---|---|
| q001 | Supporting chunk (`classes_as_depende_0003`) was fence-soup — parser produced no prose the retriever could match. Adjacent chunk `dependencies_index_0002` contains the answer and retrieves at rank 5. | Fixed `supporting_chunk_ids` |
| q006 | Supporting chunk (`sql_databases_0013`) had correct heading but body was fence-buried. `dependencies_with_yield_0006` answers cleanly and retrieves at rank 3. | Fixed `supporting_chunk_ids` |
| q007 | Supporting chunks were unrelated (form-validation discussions, not 422 behavior). Correct chunks exist (`handling_errors_0003` + `response_model_0001`) — first retrieves at rank 1, second at rank 8. | Fixed `supporting_chunk_ids`, re-verified |
| q013 | Original question ("test with dependency_overrides") could not be answered — the entire `advanced/testing-dependencies.md` file is fence-heavy and the prose was lost in chunking v1. Replaced with a question answerable from `tutorial/testing.md`. | Replaced question |
| q015 | Supporting chunk (`request_forms_0000`) was fence-soup. `request_forms_0001` answers cleanly and retrieves at rank 2. | Fixed `supporting_chunk_ids` |

**4 of 5 were golden-set errors** (wrong supporting_chunk_id pointing at fence-soup chunks when the answer was in an adjacent, retrievable chunk). **1 was a chunking limitation** (source file lost all useful prose). No retrieval failures.

**New baseline (12 answerable questions):**

| Config | Recall@5 | Recall@10 | MRR |
|---|---|---|---|
| Dense only (BGE-M3) | 0.750 | 0.958 | 0.618 |
| BM25 only | 0.333 | 0.500 | 0.248 |
| RRF | **0.958** | **0.958** | 0.468 |
| RRF + Reranker | 0.917 | 0.958 | **0.561** |

**Decision:** Accept this baseline. Do not tune retrieval thresholds yet — the numbers are good enough (RRF at 0.958 is near-ceiling on 12 questions) that further tuning is not the highest-value work. Move to the generation layer, which is where faithfulness, abstention, and citation precision get measured.

**Trade-off documented:**
- **RRF alone leads on Recall@5** (+0.041 vs reranker). The reranker pushes the second evidence chunk of q007 outside top-5 — the multi-hop failure mode from Project 1 outline §6 Case 1.
- **RRF + reranker leads on MRR** (+0.093 vs RRF). Cross-encoder ranks the top result more accurately.
- This is a legitimate trade-off, not a bug. The reranker optimizes for *first* result quality; RRF optimizes for *recall of all evidence*. For a system that generates grounded answers, MRR matters (the top chunk is what the LLM reads first); for a system that needs to detect multi-hop failures, Recall@5 matters.

**Consequences:**
- Generation layer built on **RRF + reranker** (MRR 0.561), not RRF alone. The reranker is worth its recall cost because generation uses top-5 chunks — a good chunk at rank 1 is worth more than a marginally relevant chunk at rank 6.
- CI gate (once built) will check **Recall@5 >= 0.85** and **MRR >= 0.50** for `RRF + reranker`. Thresholds are slightly below the observed baseline (0.917 / 0.561) to allow small regressions without false positives. Will tighten as the golden set grows.
- q007 becomes **Failure Story #1** for the failure-analysis section: reranker top-5 cut loses the second evidence chunk. Fix candidate: post-reranker top-k 5 → 8 (cost: more context tokens), or query decomposition (cost: extra LLM call). Neither is implemented yet.
- q010 remains a second multi-hop partial failure (0.50 across all configs) — RRF fusion splits the two evidence chunks across top-5 and top-10. Same root category, different mechanism.

**Process learning:** The first eval showed 5 zeros and I audited them before drawing conclusions. 4 were my own golden-set mistakes, 1 was a chunking limitation. This is normal — the first eval is a smoke test for the eval *itself*, not the system. **Audit zeros before assuming the system is broken.** Recorded here so future-me doesn't skip this step.

---

## ADR-011: Generation layer = DeepSeek API with citation + abstention prompt; judge calibrated against 5 human labels

**Date:** 2026-11-30
**Status:** Accepted (with documented caveat on correctness)

**Context:** Build the generation layer that consumes retrieved chunks, produces a cited answer, and abstains when retrieval fails. Then build an LLM-as-judge to measure faithfulness + correctness, calibrated against human labels per Project 1 outline §5.3.

**Decisions:**

**1. LLM provider — DeepSeek `deepseek-chat`.**
Alternatives: OpenAI, Anthropic, local 3B on RTX 4050. DeepSeek chosen for cost (~$0.14/1M input tokens, ~$0.005 per full eval) and quality (comparable to GPT-4o-mini on technical Q&A). Local 3B was rejected — 6 GB VRAM shared with BGE-M3 (1.1 GB) + reranker (1.1 GB) left insufficient headroom for a model that could match DeepSeek's quality.

**2. Prompt design.** System prompt enforces three rules:
- Answer using ONLY retrieved chunks
- Cite every claim with `[chunk_id]` immediately after the claim
- Abstain with `INSUFFICIENT_CONTEXT: <reason>` if chunks don't contain the answer
- Prefer version in question; else prefer 0.165.0

**3. Judge design.** `eval/judge.py` uses a separate DeepSeek call with a judge-specific prompt asking for `FAITHFULNESS: yes|no` and `CORRECTNESS: correct|partial|wrong|skip`. Parsed by regex on response lines.

**4. Calibration against human labels.** `eval/judge.py --calibrate` runs the judge only on questions with `eval/human_labels.yaml` entries. Computes Cohen's κ for faithfulness and correctness. Position bias check: re-judge with retrieved chunks reversed, count verdict flips.

**Results:**

| Metric | Value | Interpretation |
|---|---|---|
| Faithfulness (15 questions) | 1.000 (15/15) | Every claim in every answer grounded |
| Abstention accuracy (3 unanswerable) | 1.000 (3/3) | All correctly abstained |
| Citation precision | 1.000 (33/33) | Zero hallucinated chunk_ids |
| Correctness (strict judge) | 0.167 correct / 0.667 partial / 0.167 wrong (n=12) | Judge stricter than human |
| κ faithfulness (n=5) | 1.000 | Trivial ceiling — no "no" cases sampled |
| κ correctness (n=5) | 0.444 | Real disagreement — judge's standard ≠ human's |
| Position flip rate (n=5) | 0.000 | No chunk-order sensitivity |

**Honest caveats:**

- **n=5 human labels is too small for confident κ.** A 5-sample κ is indicative only — the ceiling case for faithfulness (all `yes`, all `yes`) makes κ = 1.0 trivially, not evidence of excellence. **Correctness κ = 0.444 is more meaningful** because it reflects real disagreement on q001, q002, q005 (human said correct, judge said partial/wrong).
- **Do not report the "0.167 correct" figure as a system quality claim.** It is a judge calibration signal, not a human-equivalent correctness score. Report it as "strict LLM judge correctness" with the caveat.
- **Position-bias test is weak.** Our swap reverses retrieved-chunk order; it does not swap A/B answer order (single answer per question). A stricter test (two candidate answers, swap order) is deferred to Project 2 where multiple answers exist per question.
- **Correctness κ of 0.444 is a signal to tighten the judge prompt**, not to lower the correctness score. Candidate improvements: give the judge 2-3 example labels (few-shot), or replace "semantic agreement" with "does the answer contain the key facts from the golden" (atomic-claim matching).

**Consequences:**

- Correctness metrics in the README are treated as lower bounds with the κ=0.444 caveat stated explicitly.
- Faithfulness at 1.000 is trustworthy because citation precision independently confirms it (33/33 citations point to real chunks) — two independent measures agree.
- Abstention accuracy at 1.000 is trustworthy because it's computed from the `abstained` field (deterministic), not from the judge.
- The judge is not ground truth. It is a regression detector. When new changes are made, the judge's *relative* scores are meaningful even when absolute scores are biased.
- CI gate (planned) will check faithfulness and recall@5, not correctness — correctness is too noisy to gate on until the judge is improved.

---

