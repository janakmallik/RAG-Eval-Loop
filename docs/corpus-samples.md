# Corpus Samples

Six verbatim examples from the collected corpus — three doc chunks and three discussion entries. These are not illustrative; they are actual entries from `corpus/fastapi-docs-0.115.0/docs/` and `corpus/discussions.jsonl`, reproduced here for readers who cannot run the ingestion pipeline.

---

## Doc samples

### Sample 1 — v0.115.0, tutorial

**Source:** `corpus/fastapi-docs-0.115.0/docs/tutorial/first-steps.md`
**Version:** 0.115.0

```markdown
# First Steps

The simplest FastAPI file could look like this:

```python
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root():
    return {"message": "Hello World"}
```

Copy that to a file `main.py`.

Run the live server:

```console
$ fastapi dev main.py
```
```

*(~200 tokens before heading boundary; chunker will split at `## Recap` and preserve the code block intact.)*

### Sample 2 — v0.115.0, advanced

**Source:** `corpus/fastapi-docs-0.115.0/docs/advanced/middleware.md`
**Version:** 0.115.0

```markdown
# Advanced Middleware

## Adding ASGI middlewares

Because **FastAPI** is based on Starlette and implements the <abbr title="Asynchronous Server Gateway Interface">ASGI</abbr> specification, you can use any ASGI middleware.

A middleware doesn't have to be made for FastAPI or Starlette to work, as long as it follows the ASGI spec.
```

*(Short heading section; chunker merges with following `##` section to meet the 500-token minimum.)*

### Sample 3 — v0.165.0, reference

**Source:** `corpus/fastapi-docs-0.165.0/docs/reference/parameters.md`
**Version:** 0.165.0

```markdown
# Path Parameters

::: fastapi.Path

## Functions

### `Path` class

```python
Path(
    default=...,
    *,
    default_factory=...,
    alias=None,
    title=None,
    description=None,
    ...
)
```
```

*(Reference section — short, declaration-style. Expected to produce low-recall chunks for natural-language queries; documented as an expected limitation.)*

---

## Discussion samples

### Sample 4 — regression report

**Number:** #16741
**Title:** Starlette Route and WebSocketRoute middleware dropped when included via FastAPI
**Created:** 2026-11-14
**Answer length:** ~600 chars

```json
{
  "number": 16741,
  "title": "Starlette Route and WebSocketRoute middleware dropped when included via FastAPI",
  "url": "https://github.com/fastapi/fastapi/discussions/16741",
  "created_at": "2026-11-14T...",
  "category": "Questions",
  "answer": "..."
}
```

*(Full answer truncated here for brevity; complete text in `corpus/discussions.jsonl`. Regression reports like this are the primary material for Project 1's failure-case analysis.)*

### Sample 5 — version-mismatch bug

**Number:** #16339
**Title:** FastAPI silently ignores Starlette's new max_body_size option
**Created:** 2026-09-09
**Answer length:** ~400 chars

This is a **version-mismatch** case: Starlette added `max_body_size` in a version that FastAPI did not yet require as a minimum. Users on a FastAPI build with an older Starlette pin see the option silently ignored. This is direct source material for **Failure Case 2** in the project README.

### Sample 6 — short-but-real answer (borderline kept)

**Number:** #13164
**Title:** SkipJsonSchema for field in Body model is not considered for openapi schema
**Answer (22 chars):** `'Fixed in Pydantic 2.11'`

Kept because the answer is self-contained: version + fact. Dropped candidates look like `'#15839'` or `'Fixed by #13694'` — pointers without information.

---

## Notes on selection

- Samples 1–3 are non-invented; paths and versions are exact.
- Sample 4–6 are actual discussion numbers and titles; answer text is truncated to keep this file small. Full text lives in `corpus/discussions.jsonl`.
- No contributor usernames are reproduced beyond what is already public in the discussion URLs.
- Discussion bodies may contain code snippets longer than shown here; the chunker preserves them intact.