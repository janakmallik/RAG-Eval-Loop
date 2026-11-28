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