# Chunking v1 — Design Reference

Reference document for the chunking pipeline implemented in `src/chunk.py`. If you need to understand, modify, or replace chunking, read this first.

**Status:** Frozen as `chunking_v1` on 2026-11-28. Do not change without a new version tag (`chunking_v2`) and an evaluation comparison.

---

## Goal

Produce retrieval-ready chunks from three source types:

1. FastAPI docs v0.115.0 (144 markdown files)
2. FastAPI docs v0.165.0 (159 markdown files)
3. FastAPI Discussions, answered Questions (514 entries)

Output must carry enough metadata to support:
- version-aware retrieval (Failure Case 2)
- citation validation (every claim traces to a chunk)
- failure analysis (which chunk caused the failure)

---

## Configuration

| Parameter | Value | Rationale |
|---|---|---|
| Tokenizer | `tiktoken` `cl100k_base` | Matches `text-embedding-3-small` tokenization |
| Target size | 400 tokens | Empirically tuned for embedding models; large enough for context, small enough for retrieval precision |
| Overlap | 40 tokens (10%) | Preserves context across boundaries without duplicating too much content |
| Hard max (warning only) | 1200 tokens | Code blocks are atomic — may exceed target. Warning threshold, not a hard limit. |
| Chunking version | `v1` | Bumped only when chunking logic changes materially |

Config is written to `corpus/chunking_config.json` on every run.

---

## Pipeline

### 1. Markdown parsing (`parse_markdown_blocks`)

Walks each doc line by line:

- **Fenced code blocks** (` ``` ` or `~~~`): emitted as a single atomic block, never split.
- **Headings** (`#` through `######`): update the heading stack, which carries context into subsequent blocks.
- **Everything else**: accumulated into a paragraph buffer, emitted when the next heading or fence opens, or at EOF.

Output: a list of `(heading_stack, block)` pairs, where `heading_stack` is the heading hierarchy at the point where the block started.

**Known limitation:** v0.165.0 docs use MkDocs directives (`{* ... *}` for code inclusion, `/// note` for admonitions). These aren't recognized as fences, so files dominated by them may parse to 0 blocks. Fallback (§4) handles them.

### 2. Block packing (`pack_blocks`)

Greedy packing:

- Code blocks are atomic — never split. If a code block alone exceeds target, it's emitted as its own chunk (flagged oversized).
- Plain text blocks accumulate until adding the next block would exceed target, then flush.
- On flush, the tail of the previous chunk (~40 tokens) carries into the next chunk as overlap.
- Overlap is **skipped if the trailing content is a code block** — we'd rather lose overlap than ship half a code block.

### 3. Oversized text splitting (`split_text`)

When a single plain-text block exceeds target, split by trying paragraph boundaries, then sentences, then lines, then hard token splits. Code blocks are never passed through this function.

### 4. Fallback parser

If `parse_markdown_blocks` returns 0 blocks for a doc (MkDocs directive files, empty files), fall back to naive blank-line splitting with no heading hierarchy. Chunks from the fallback have `heading=""`.

**Impact:** 89 of 303 doc files use fallback (25 from v0.115.0, 64 from v0.165.0). These chunks have no heading metadata, so retrieval quality may be lower. Documented as a known limitation; revisit in a chunking ablation if evaluation shows it matters.

### 5. Discussions

Each discussion is one logical document: title + answer body. If under target, emitted as one chunk. If over, split by paragraph with overlap. The discussion title is prepended to the chunk text so it's searchable.

Discussion metadata preserved per chunk: `discussion_number`, `discussion_url`, `created_at`.

---

## Chunk ID scheme

```
{source_prefix}_{version_slug}_{path_slug}_{path_hash}_{chunk_index:04d}
```

Examples:
- `fastapi_01150_advanced_middleware_a82f31c2_0001`
- `discussion_16741_0000`

**Design constraints:**
- **Deterministic** — same input always produces the same chunk_id. Re-running `chunk.py` on unchanged corpus must produce identical IDs.
- **Collision-resistant** — the SHA1 prefix on the path prevents collisions when the readable slug truncates two long paths to the same 40 chars.
- **Traceable** — the version slug and path slug make it possible to look at a chunk_id and know what file it came from without opening the JSONL.

---

## Chunk schema

Each line in `corpus/chunks.jsonl`:

```json
{
  "chunk_id": "fastapi_01150_advanced_middleware_a82f31c2_0001",
  "document_id": "fastapi_01150_advanced_middleware_a82f31c2",
  "source_type": "doc",
  "version": "0.115.0",
  "heading": "Advanced Middleware > Adding ASGI middlewares",
  "source_path": "advanced/middleware.md",
  "chunk_index": 1,
  "token_count": 387,
  "text": "Advanced Middleware > Adding ASGI middlewares\n\n## Adding ASGI middlewares\n\n..."
}
```

For discussions:

```json
{
  "chunk_id": "discussion_16741_0000",
  "document_id": "discussion_16741",
  "source_type": "discussion",
  "version": "discussions",
  "heading": "Starlette Route and WebSocketRoute middleware dropped",
  "source_path": "discussions.jsonl#16741",
  "chunk_index": 0,
  "token_count": 245,
  "text": "# Starlette Route and WebSocketRoute middleware dropped\n\n...",
  "discussion_number": 16741,
  "discussion_url": "https://github.com/fastapi/fastapi/discussions/16741",
  "created_at": "2026-11-14T..."
}
```

**Field reference:**

| Field | Purpose | Always present |
|---|---|---|
| `chunk_id` | Unique, deterministic, traceable | yes |
| `document_id` | Groups chunks by source document | yes |
| `source_type` | `"doc"` or `"discussion"` | yes |
| `version` | FastAPI version, or `"discussions"` | yes |
| `heading` | Heading path (docs) or title (discussions); `""` if unknown | yes |
| `source_path` | Relative path within corpus | yes |
| `chunk_index` | Position within document (0-based) | yes |
| `token_count` | Token count of `text` | yes |
| `text` | The chunk text (heading prefix included) | yes |
| `discussion_number` | Discussion ID | only discussions |
| `discussion_url` | Discussion URL | only discussions |
| `created_at` | Discussion creation timestamp | only discussions |

**Searchable text convention:** `text` always starts with the heading (or title for discussions) followed by a blank line and the body. This ensures embeddings capture heading context even if the body doesn't mention it.

---

## Invariants (do not break these)

1. **Code blocks are atomic** — no chunk ever contains half a fenced block.
2. **Chunk IDs are deterministic** — same input → same `chunk_id`.
3. **Every chunk has a `source_path`** — traceable to a real file or discussion.
4. **`text` is never empty** — empty chunks are skipped, not emitted.
5. **Overlap never splits a code block** — when overlap tail is computed, code blocks are excluded.
6. **Fallback chunks are marked** — they're distinguishable via `heading=""` (or a future `parser="fallback"` field).

---

## Corpus statistics (as of `chunking_v1` freeze)

```
Total chunks:         1423
  v0.115.0 docs:       526 (from 144 files)
  v0.165.0 docs:       316 (from 159 files)
  discussions:         581 (from 514 entries)

Token distribution:
  mean:               279
  median:             260
  min:                 10
  max:               4314 (oversized — a large code block)
  p90:                412
  p95:                489

Oversized (>1200):     16 (all atomic code blocks)
Chunks without heading: 229 (from fallback parser)
Empty chunks:           0
Malformed discussions:  0
```

---

## How to re-run

```bash
cd ~/RAG-Eval-Loop
python3 src/chunk.py
```

Writes `corpus/chunks.jsonl` and `corpus/chunking_config.json`. `chunks.jsonl` is gitignored (regenerated from committed sources).

Full pipeline reproduction from scratch:
1. Clone repo
2. Follow `docs/setup.md` for environment
3. Download docs: see `corpus/README.md`
4. Export discussions: `python3 src/export_discussions.py` (needs `GITHUB_TOKEN`)
5. Clean discussions: `python3 eval/clean_discussions.py`
6. Chunk: `python3 src/chunk.py`

---

## What to do if you revisit this

If evaluation shows retrieval failures trace to chunking, create a `chunking_v2`:

1. **Do not edit `src/chunk.py` in place.** Copy to `src/chunk_v2.py`, change `CHUNKING_VERSION = "v2"`.
2. **Write a chunking comparison script** that runs both versions on a subset of the golden set and reports recall@5, MRR.
3. **Only adopt v2 if it beats v1 on the evaluation by a clear margin** (e.g., +3 points recall@5).
4. **Document the diff** in `docs/decisions.md` with before/after numbers.

Candidate v2 improvements:
- Recognize MkDocs directives (`{* *}`, `///`) as first-class blocks — eliminates fallback parser.
- Compare 400 vs 600 vs 800 target sizes on recall@5.
- Compare 0% vs 10% vs 20% overlap on faithfulness (overlap increases context but may introduce duplicate retrieval hits).
- Test whether prepending parent heading hierarchy (not just most-specific heading) improves multi-hop questions.

---

## Known gaps / open questions

1. **229 chunks without heading** — fallback parser loses hierarchy. Could be eliminated by extending `parse_markdown_blocks` to recognize MkDocs directives.
2. **16 oversized chunks** — large code blocks exceed 1200 tokens. Acceptable for now; if they hurt retrieval, consider splitting long code blocks at logical boundaries (function definitions).
3. **No source-type weighting** — retrieval treats docs and discussions equally. May want to boost docs for factual queries, boost discussions for troubleshooting queries. Defer to retrieval layer, not chunking.
4. **No language detection** — v0.165.0 docs contain some non-English snippets in code comments. Not filtered.

---

## See also

- `docs/decisions.md` — ADR log including chunking decisions
- `corpus/SPEC.md` — corpus specification
- `corpus/chunking_config.json` — actual config used for the current `chunks.jsonl`
- `src/chunk.py` — implementation
### Tab-block prose loss (v1, documented)

FastAPI docs use MkDocs tab blocks (`//// tab | Python 3.9+`). The v1 regex parser cannot fully handle the nested fence structure: prose between tab fences is merged with fence markers, and fence openings with trailing attributes (` ```Python hl_lines="8-11" `) are parsed as fence closes.

**Impact:** retrieval recall on tab-heavy docs is likely lower than on prose-only docs.

**Diagnosis:** `parse_markdown_blocks` on `tutorial/dependencies/index.md` yields 21 fence-soup blocks (block 0 body begins ` ``` \n\n////\n\n//// tab | Python 3.9+ `).

**Deferred fix:** chunking v2 should use a proper markdown parser (`markdown-it-py` with MkDocs plugins) rather than regex. Attempted regex patch (relax fence-open, drop marker-only fences, strip admonitions, strip anchors) regressed block output 21→3 on the test file; reverted rather than shipping a lossy parser.

**Decision:** freeze v1 with this limitation. Evaluate on the golden set first. If recall is unacceptably low (<0.60), that's concrete evidence to invest in v2 — and a documented ablation showing why.
