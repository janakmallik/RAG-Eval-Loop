# Failure Analysis

Four documented failure stories from the retrieval + generation pipeline. Each has trace evidence, root cause, and either a fix or a documented decision to defer.

This is the most important doc in the project. The signal here is not "the system works" — it's "I know how it fails and I measured each failure."

---

## Story 1 — Reranker top-5 cut regresses multi-hop q007

**Question:** q007 — *"If a client sends an invalid value to a Pydantic-typed endpoint, what HTTP status code does FastAPI return, and does the endpoint function still execute?"*

**What broke:** RRF alone retrieves both supporting chunks in top-5 (recall@5 = 1.00). RRF + reranker retrieves only one (recall@5 = 0.50). The reranker regresses the exact failure mode that multi-hop questions test.

**Trace evidence** (from `eval/results_retrieval.json`):

| Config | Rank of `handling_errors_0003` (supporting #1) | Rank of `response_model_0001` (supporting #2) | Recall@5 |
|---|---|---|---|
| RRF | 3 | 4 | 1.00 |
| RRF + Reranker | 1 | 8 | 0.50 |

**Root cause:** the cross-encoder scores `response_status_code_0000` higher than `response_model_0001` because "HTTP status code" appears verbatim in both the query and that chunk. The chunk that explains *why* validation failures happen before the handler (`response_model_0001`) uses different vocabulary ("validate the returned data," "missing a field") and scores lower.

**Downstream effect:** with only `handling_errors_0003` in context, the generator abstained on q007 (see Story 3). The retrieval failure propagates to the generation layer.

**Fix candidates:**
- **A:** raise post-reranker top-k from 5 → 8. Cost: ~40% more context tokens per query. Would likely catch `response_model_0001` at rank 8.
- **B:** heading-match boost — chunks whose heading contains query key terms get a pre-reranker boost.
- **C:** query decomposition — split multi-entity questions before retrieval.

**Status:** deferred. Not implemented. The trade-off between top-k 5 vs 8 is one of the required experiments for the README, planned for a follow-up iteration.

**Trace evidence:** Run `TRACING_ENABLED=1 python3 src/generate.py "If a client sends an invalid value to a Pydantic-typed endpoint..."` with Phoenix running. In the `retrieve` span, `chunk_ids.final` shows `response_model_0001` **missing** from the top-5 (it is at rank 8 pre-rerank). <!-- Screenshot: `docs/screenshots/trace-q007-retrieval.png`. -->
---

## Story 2 — RRF fusion loses q010's second evidence chunk

**Question:** q010 — *"If a dependency raises HTTPException, does the path operation function's return still execute, and what response does the client see?"*

**What broke:** both supporting chunks exist in the corpus, but they never appear together in top-10 for any config. Recall@10 = 0.50 across all four configurations.

**Trace evidence** (from `eval/results_retrieval.json`):

| Config | `release_notes_0004` in top-10? | `handling_errors_0001` in top-10? | Recall@5 | Recall@10 |
|---|---|---|---|---|
| Dense only | yes (rank 3) | no | 0.00 | 0.50 |
| BM25 only | no | yes (rank 10) | 0.00 | 0.00 |
| RRF | yes (rank 3) | no | 0.50 | 0.50 |
| RRF + Reranker | yes (rank 3) | no | 0.50 | 0.50 |

**Root cause:** the two evidence chunks are semantically far apart. `release_notes_0004` describes *behavior* ("dependencies with yield, HTTPException, and exception handlers in the sequence diagram"). `handling_errors_0001` describes the *API for raising HTTPException*. Neither is "half" of the answer — together they fully answer the question. But neither dense nor BM25 can bridge the gap because the query mentions "HTTPException" and "path operation" — semantically closer to release notes than to the tutorial chunk. This is **query-composition failure**, not reranker failure.

**Fix candidates:**
- **A:** query decomposition — generate sub-queries (`"HTTPException raised in dependency"`, `"path operation function executes?"`) and fuse.
- **B:** reciprocal rank fusion with doc-type diversity prior — ensure at least one tutorial and one release-notes chunk in top-5.
- **C:** explicit multi-hop handling — if query contains "and", "while", "both", expand.

**Status:** deferred. Query decomposition is the correct fix; it costs an extra LLM call per query.

---

## Story 3 — Generation correctly abstains when retrieval fails (q007)

**Question:** same q007 from Story 1.

**What broke:** the generated answer was `INSUFFICIENT_CONTEXT: ...` — a correct abstention from the generation layer.

**Why this counts as a failure:** q007 is marked `answerable: true` in the golden set. The retrieval failure (Story 1) means the generator only saw chunks that *mention* validation but don't state the 422 behavior. The generator correctly identified that it did not have enough context and abstained.

**Trace evidence** (from `eval/generation_results.json`):

- **Retrieved chunks passed to generator:** `handling_errors_0003`, `response_status_code_0000` (x2), plus 2 unrelated
- **Answer:** `INSUFFICIENT_CONTEXT: The provided chunks do not state the HTTP status code FastAPI returns for invalid request data...`
- **Correct behavior:** this is what the abstention prompt is *supposed* to do.

**Root cause:** the failure is upstream (retrieval, Story 1). The generator's behavior is correct.

**Why this is a useful failure story:** it separates two failure modes that look identical from the outside:
- "The system hallucinated an answer" — bad
- "The system correctly abstained because it wasn't given the answer" — good

**Decision:** do not modify the abstention prompt. Do not relax the abstention rule. Fix retrieval (Story 1) instead — when the second chunk enters top-5, q007 will generate correctly.

**Trace evidence:** Same trace as Story 1. The `generate` span has `abstained=true`, `chunks.count=5`, and the answer field shows `INSUFFICIENT_CONTEXT`. This confirms the abstention is downstream of the retrieval miss — not a generation failure.
---

## Story 4 — Golden-set error caught by the model (q005)

**Question:** q005 — *"What happens if you forget to pass parameters to a function added to `BackgroundTasks`?"*

**What broke:** our golden answer was wrong.

**Original golden answer:**
> No error is raised at the `add_task()` call. FastAPI schedules the function, but because arguments are missing, the function fails silently inside the background executor — it may appear to 'run forever' or fail without surfacing the error to the client.

**What the model answered:**
> If you forget to pass required parameters to a function added via `BackgroundTasks.add_task()`, it does not silently run forever — it throws a `TypeError` such as `background_task_fn() missing 1 required positional argument: 'param2'`. The discussion's original claim that it "just runs forever" was corrected in an update to that same chunk.

**Diagnosis:** the supporting chunk (`discussion_12775_0000`) contains a title that says *"just runs forever"* — and then a later `UPD:` line that says:

> UPD: Actually, it's not "just runs forever". It throws the error:
> `TypeError: background_task_fn() missing 1 required positional argument: 'param2'`

Our golden set was written from the *title* only — we missed the correction in the body. The model read the whole chunk and correctly reported the corrected behavior.

**Fix:** golden answer updated 2026-11-29 to:

> If you forget to pass required parameters, `add_task()` does not raise at the call site, but the task function raises `TypeError` when FastAPI invokes it in the background executor. The client has already received the response, so the error surfaces only in server logs. Discussion 12775 documents this, including a UPD section correcting the original 'just runs forever' claim.

**What this proves:** the LLM is doing real reading, not pattern-matching. It picked up the correct behavior from a comment that *contradicted* the chunk title. If the model had been playing safe, it would have matched the title. It didn't.

**Process learning:** golden-set construction rules updated — **read every supporting chunk end-to-end, including UPD/EDIT/UPDATE sections and any line after a title that contradicts it.** Keyword search returns the right *chunk*, but the chunk may contain its own correction.

---

## Cross-cutting themes

1. **Retrieval regressions propagate.** Three of the four stories start at retrieval, not generation. When retrieval loses evidence, generation either hallucinates (bad) or abstains (correct). The distinction matters.

2. **Multi-hop is the hardest case.** Both retrieval failures (Stories 1 and 2) involve multi-hop questions where two evidence chunks must appear together. Neither RRF nor reranker is designed for this. Query decomposition is the class of fix.

3. **The judge is a metric, not ground truth.** κ = 0.444 on correctness (see README) shows the judge's standard is stricter than a human reader's. Correctness numbers are lower bounds.

4. **The model can catch golden-set errors.** Story 4 is the strongest evidence the pipeline works end-to-end: the model read the source, ignored the misleading title, and produced the correct answer. This is the opposite of "the system blindly matched keywords."

---

## See also

- `eval/results_retrieval.json` — raw retrieval results all stories reference
- `eval/generation_results.json` — raw generation outputs
- `eval/judge_calibration.json` — judge vs human on 5 labels
- `docs/decisions.md` — ADR-010 (retrieval baseline), ADR-011 (judge calibration)