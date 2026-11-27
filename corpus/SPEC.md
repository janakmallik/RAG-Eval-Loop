# Corpus Specification

## Sources
- FastAPI official docs, version 0.115.0 (tag `0.115.0` on github.com/fastapi/fastapi)
- FastAPI official docs, version 0.165.0 (tag `0.165.0`, latest stable as of 2026-11-27)
- FastAPI GitHub Discussions, Questions category, answered, 2024-09-01 → 2026-11-27

## Inclusion rules
- Docs: all `.md` files under `docs/en/docs/`
- Discussions: query `category:Questions is:answered created:2024-09-01..2026-11-27`
  (~600 discussions, 21 pages of ~30 per page)

## Exclusion rules
- `docs_src/` not ingested in v1 (deferred to Week 2 stretch)
- Discussions about non-English docs
- Duplicates
- `is:closed` NOT applied — answered-but-open discussions are included on purpose

## Metadata per chunk
document_id, chunk_id, version, heading, source_path, scraped_at

## Version strategy
Two snapshots (0.115.0 + 0.165.0) so Failure Case 2 (version mismatch) is reproducible:
asking a 0.115 question against the 0.165 corpus must trigger abstention.

## Chunk count target
Measured after ingestion, not before. Expected 5,000–15,000.

## Resolved
1. Issue source: **Discussions, not Issues** (`question` label migrated to Discussions)
2. Latest stable: **0.165.0**
3. Answered filter: `is:answered` (not `label:answered`); `is:closed` omitted deliberately