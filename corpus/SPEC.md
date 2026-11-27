# Corpus Specification

## Sources
- FastAPI official docs, version 0.115.0 (tag `0.115.0` on github.com/fastapi/fastapi)
- FastAPI official docs, latest stable (tag TBD at scrape time, ~0.162.x)
- FastAPI GitHub issues: closed, labels [TBD after check], 2023-09-01 → 2026-11-27

## Inclusion rules
- Docs: all `.md` files under `docs/en/docs/`
- Issues: closed, has at least one maintainer reply, has ≥1 comment beyond the original post

## Exclusion rules
- `docs_src/` not ingested in v1 (deferred to Week 2 stretch)
- Issues about non-English docs
- Issues that are feature requests with no resolution
- Duplicate issues (keep the one referenced by the others)

## Metadata per chunk
document_id, chunk_id, version, heading, source_path, scraped_at

## Version strategy
Two snapshots so that Failure Case 2 (version mismatch) is reproducible:
asking a 0.115 question against the latest corpus must trigger abstention.

## Chunk count target
Measured after ingestion, not before. Expected 5,000–15,000.

## Open questions (resolve before scrape)
1. Which issue labels currently return results in late 2026?
2. What is the current latest stable FastAPI version as of scrape date?