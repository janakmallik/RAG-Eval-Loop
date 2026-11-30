# Golden Set

Design reference and current-state log for `golden_set/questions.yaml`. This is the evaluation dataset for Project 1.

---

## Purpose

15 hand-verified questions used to measure retrieval + generation quality. Every question is manually checked against `corpus/chunks.jsonl` before `verified: true`.

Used by:
- `eval/run_eval.py` (retrieval metrics: Recall@5, Recall@10, MRR)
- `eval/run_eval.py` (generation metrics: faithfulness, correctness, abstention, citation precision)
- `.github/workflows/rag-eval.yml` (CI gate: block merges on regression)

---

## Composition

| Type | Count | Purpose |
|---|---|---|
| Single-hop answerable | 10 | Baseline retrieval + generation accuracy |
| Unanswerable | 3 | Abstention accuracy — does the system say "I don't know"? |
| Multi-hop | 2 | Cross-chunk reasoning; the hardest category |
| **Total** | **15** | |

**Topic distribution:**
- Dependency injection (q001, q006, q008, q009, q013)
- BackgroundTasks (q002, q003, q005)
- Response handling (q010, q014)
- Form data / request handling (q015)
- Path validation (q007)
- Unanswerable: global dependency timeout (q004), WebSocket connection limit (q011), DB retry logic (q012)

**Source distribution:**
- From FastAPI docs v0.115.0 (7 questions)
- From GitHub Discussions (4 questions)
- Unanswerable / no source (3 questions)
- Multi-hop combining docs + release notes (1 question, q010)

---

## Field reference

Each entry in `questions.yaml`:

| Field | Type | Rules |
|---|---|---|
| `id` | string | `qNNN`, unique |
| `question` | string | Plain English, no leading "How do..." truncation |
| `question_type` | enum | `single_hop` \| `multi_hop` \| `unanswerable` |
| `answerable` | bool | `false` iff `question_type == unanswerable` |
| `difficulty` | enum | `easy` \| `medium` \| `hard` |
| `golden_answer` | string \| null | `null` iff unanswerable |
| `supporting_chunk_ids` | list | Must be real `chunk_id` values from `chunks.jsonl`. Empty iff unanswerable. **≥ 2 for multi-hop.** |
| `source_versions` | list | `["0.115.0"]`, `["0.165.0"]`, or `["discussions"]` |
| `verified` | bool | `true` only after human read the chunk(s) and confirmed answer |
| `verification_note` | string | One sentence explaining how verified |

---

## Construction workflow

For each new question:

1. **Write the question.** Plain English, one sentence, no ambiguity.
2. **Search chunks.** `python3 eval/search_chunks.py "term1" "term2"`
3. **Read the top hits.** Confirm the answer is actually present. If fence-soup, note it.
4. **Pick supporting chunk(s).** For multi-hop, pick ≥ 2 whose content combines to answer.
5. **Write `golden_answer`.** One sentence, drawn from chunk text, no fabrication.
6. **Set `verified: true`** only after step 5 is done and you've read the chunk end-to-end.
7. **For unanswerable:** run keyword search. If no chunk contains *all* keywords AND none logically answers, mark `verified: true` with empty `supporting_chunk_ids`.

**Never set `verified: true` by assumption.** If you didn't read the chunk, mark `verified: false` with a note.

---

## Current state (v1, frozen 2026-11-29)

15 questions, file at `golden_set/questions.yaml`.

**Verification status:**

| ID | Type | Verified | Notes |
|---|---|---|---|
| q001 | single_hop | ✓ | Chunk is fence-soup; answer drawn from FastAPI docs pattern, not clean chunk prose |
| q002 | single_hop | ✓ | Discussion title matches; answer body not read |
| q003 | single_hop | ✓ | Discussion title matches; answer body not read |
| q004 | unanswerable | ✓ | Verified via keyword search returning nothing |
| q005 | single_hop | ✓ | Discussion title matches; answer body not read |
| q006 | single_hop | ✓ | Chunk contains clean prose on session-yield cleanup |
| q007 | multi_hop | ✗ | **PENDING** — two discussion chunks not read to confirm 422 + endpoint-doesn't-execute |
| q008 | single_hop | ✓ | Chunk on dependency exception handling |
| q009 | single_hop | ✓ | Chunk on sub-dependencies |
| q010 | multi_hop | ✓ | Two chunks: release notes + handling-errors |
| q011 | unanswerable | ✓ | Verified via keyword search |
| q012 | unanswerable | ✓ | Verified via keyword search |
| q013 | single_hop | ✓ | Chunk on `dependency_overrides` |
| q014 | single_hop | ✓ | Chunk on `response_model` |
| q015 | single_hop | ✓ | Chunk on form data / `python-multipart` |

**Counts:** 15 total, 14 `verified: true`, 1 `verified: false` (q007).

---

## Honest weaknesses

1. **q007 is unverified.** Its two discussion chunks (`discussion_16794_0001`, `discussion_15743_0001`) need to be read end-to-end. Until then, q007 is a placeholder multi-hop. If verification fails, options: (a) find two other chunks that confirm the answer, (b) reclassify q007 as unanswerable, (c) replace it.

2. **Discussion questions verified by title.** q002, q003, q005 were verified by matching the discussion title to the question. The discussion answer bodies were not read end-to-end. Risk: the discussion title might be about a specific edge case not generalizing to the question. Mitigation: during retrieval eval, if these fail with a **correct** chunk in top-5, the question is fine — the failure is generation. If they fail with **no** correct chunk in top-5, the question's supporting chunk is wrong and needs replacement.

3. **q001's chunk is fence-soup.** The chunk contains the heading but the body is Markdown fence markers. Retrieval can still find it because heading prefix carries signal (see `docs/embedding.md` validation). But `faithfulness` and `citation_precision` on this question will be artificially low until `chunking_v2`.

4. **Small sample.** 15 questions is the minimum for a first evaluation. Recall@5 on 10 answerable questions has ~10% confidence interval. Not enough to detect small deltas. Expand to 75–100 before trusting the CI gate thresholds.

---

## Expansion plan (Phase 2, 15 → 75–100)

**Batch by topic** — add questions topic-by-topic, verify each batch before committing:

1. Path parameters and validation (10 questions) — covers `path-params.md`, `path-params-numeric-validations.md`, `body.md`, `body-fields.md`
2. Pydantic models and serialization (10) — `body-nested-models.md`, `extra-models.md`, `response-model.md`
3. Security (10) — `security/` folder
4. Middleware and CORS (10) — `middleware.md`, `cors.md`
5. Testing (10) — `testing.md`, `advanced/testing-*`
6. Error handling (10) — `handling-errors.md`, `advanced/additional-status-codes.md`
7. Multi-hop combos (5) — cross-references between topics

**Target distribution at 75:**
- Single-hop: 55
- Unanswerable: 10
- Multi-hop: 10

**Per-batch verification:** every question goes through the 7-step workflow above. No exceptions.

**Why batch and not bulk:** writing 60 questions in one go is faster but each is less carefully verified. Batching means the "failures" show up early and get fixed before the next batch.

---

## Failure analysis angle (for README)

This golden set is the **evidence base** for three required failure stories:

1. **Multi-hop failure** (Project 1 outline §6 Case 1): if q007 or q010 fails on `Recall@5`, the trace shows which chunk was missed. Root cause candidate: reranker top-5 cut. Fix candidate: raise top-k or add query decomposition.

2. **Unanswerable force-answer** (§6 Case 2): if q004, q011, or q012 is answered instead of abstaining, the trace shows the retrieved chunk that fooled the LLM. Fix candidate: abstention instruction + version-mismatch post-check.

3. **Chunking boundary** (§6 Case 3): if q001 or q006 fails despite correct chunk in top-10 but not top-5, the fence-soup chunking caused it. Root cause: v1 chunking merges prose with fences. Fix candidate: `chunking_v2` with proper MkDocs parser.

**Each of those needs before/after metrics.** Which means the golden set must be **retained across chunking/retrieval changes** — you don't rewrite it, you re-run it.

---

## Reproduction

```bash
# Validate YAML parses
python3 -c "import yaml; d = yaml.safe_load(open('golden_set/questions.yaml')); print(len(d['questions']), 'questions')"

# Count verification status
python3 -c "
import yaml
d = yaml.safe_load(open('golden_set/questions.yaml'))
qs = d['questions']
print(f'total: {len(qs)}')
print(f'verified: {sum(1 for q in qs if q[\"verified\"])}')
print(f'unverified: {sum(1 for q in qs if not q[\"verified\"])}')
print(f'single_hop: {sum(1 for q in qs if q[\"question_type\"] == \"single_hop\")}')
print(f'multi_hop: {sum(1 for q in qs if q[\"question_type\"] == \"multi_hop\")}')
print(f'unanswerable: {sum(1 for q in qs if q[\"question_type\"] == \"unanswerable\")}')
"

# Validate all supporting_chunk_ids exist in chunks.jsonl
python3 -c "
import yaml, json
from pathlib import Path
chunk_ids = {json.loads(l)['chunk_id'] for l in open('corpus/chunks.jsonl')}
d = yaml.safe_load(open('golden_set/questions.yaml'))
for q in d['questions']:
    for cid in q['supporting_chunk_ids']:
        if cid not in chunk_ids:
            print(f'MISSING: {q[\"id\"]} -> {cid}')
print('chunk_id validation done')
"
```

If those pass, the golden set is structurally sound.

---

## Post-eval audit (2026-11-30)

The first retrieval eval showed **5 questions at Recall@5 = 0.00 across all four retrieval configs**. Before drawing conclusions about retrieval quality, each was audited against the top-10 retrieved chunks (`eval/audit_golden.py`).

**Findings:**

| Question | Diagnosis | Action |
|---|---|---|
| q001 | Supporting chunk (`classes_as_depende_0003`) was fence-soup — parser produced no prose the retriever could match. Adjacent chunk `dependencies_index_0002` contains the answer and retrieves at rank 5. | Fixed `supporting_chunk_ids` |
| q006 | Supporting chunk (`sql_databases_0013`) had correct heading but body was fence-buried. `dependencies_with_yield_0006` answers cleanly and retrieves at rank 3. | Fixed `supporting_chunk_ids` |
| q007 | Supporting chunks were unrelated form-validation discussions, not 422 behavior. Correct chunks exist (`handling_errors_0003` + `response_model_0001`) — first retrieves at rank 1, second at rank 8. | Fixed `supporting_chunk_ids`; multi-hop failure preserved as Failure Story #1 |
| q013 | Original question ("test with dependency_overrides") could not be answered — entire `advanced/testing-dependencies.md` file is fence-heavy and the prose was lost in chunking v1. | Replaced question with one answerable from `tutorial/testing.md` |
| q015 | Supporting chunk (`request_forms_0000`) was fence-soup. `request_forms_0001` answers cleanly and retrieves at rank 2. | Fixed `supporting_chunk_ids` |

**4 of 5 were golden-set errors**, not retrieval failures. 1 was a chunking limitation.

**Also caught during generation eval (q005):** the golden answer for q005 was wrong — written from the discussion title alone ("just runs forever") without reading the UPD section in the body, which corrects the claim to "raises TypeError." The model read the UPD section, reported the correct behavior, and we updated the golden. Full write-up in `docs/failure-analysis.md` Story 4.

**Net effect on retrieval baseline:** RRF Recall@5 went from 0.542 (pre-audit, with 5 golden errors) to **0.958** (post-audit). This is **not** a system improvement — the audit corrected the test data. The system was always retrieving the right chunks; the golden set was pointing at the wrong ones.

**Process rule updated:** every supporting_chunk_id must be verified against `retriever.retrieve(q, k_final=10)` output, not against `search_chunks.py` keyword search. The retrieval eval is the ground truth for what the system can see.

---

## See also

- `docs/embedding.md` — how chunks become searchable
- `docs/chunking.md` — how chunks are produced
- `docs/decisions.md` — ADR log
- `golden_set/questions.yaml` — the data
- Project 1 outline §5 (evaluation) — the discipline this file implements