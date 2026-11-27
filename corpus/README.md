# Corpus

This directory contains the source material for RAG-Eval-Loop.

## Sources

### FastAPI official documentation (two version snapshots)
- **v0.115.0** — historical snapshot, tag `0.115.0`, scraped 2026-11-27
- **v0.165.0** — latest stable snapshot, tag `0.165.0`, scraped 2026-11-27

Source: `https://github.com/fastapi/fastapi/archive/refs/tags/<version>.tar.gz`
Path within archive: `docs/en/docs/`
Counts: 144 markdown files (v0.115.0), 159 markdown files (v0.165.0)

### FastAPI GitHub Discussions
- Filter: `category:Questions is:answered created:2024-09-01..2026-11-27`
- Scraped 2026-11-27 via GraphQL (`src/export_discussions.py`)
- Raw export: 526 discussions
- Cleaned corpus: **514** (dropped 12 answers under 20 chars — all pure cross-references)

Source: `https://github.com/fastapi/fastapi/discussions`

## Files

| File | Contents | Size |
|---|---|---|
| `SPEC.md` | Formal corpus specification (versions, filters, metadata schema) | — |
| `fastapi-docs-0.115.0/docs/` | Markdown docs, v0.115.0 | 144 files |
| `fastapi-docs-0.165.0/docs/` | Markdown docs, v0.165.0 | 159 files |
| `discussions.jsonl` | Cleaned discussions, one JSON per line | 514 lines |
| `raw-discussions/` (gitignored) | Unfiltered GraphQL export | 526 lines |

## Reproduction

```bash
# Docs snapshots
mkdir -p corpus/fastapi-docs-0.115.0 corpus/fastapi-docs-0.165.0
cd corpus/fastapi-docs-0.115.0
curl -L https://github.com/fastapi/fastapi/archive/refs/tags/0.115.0.tar.gz | \
  tar -xz --strip-components=3 --wildcards '*/docs/en/docs/*'
# (same for 0.165.0)

# Discussions (requires GITHUB_TOKEN with public_repo + read:discussion)
python3 src/export_discussions.py
python3 eval/clean_discussions.py


