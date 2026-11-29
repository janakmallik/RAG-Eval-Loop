#!/usr/bin/env python3
"""Diagnose chunk count discrepancy between doc versions."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rows = [json.loads(l) for l in open(ROOT / "corpus/chunks.jsonl")]
v165 = [r for r in rows if r["version"] == "0.165.0"]
v115 = [r for r in rows if r["version"] == "0.115.0"]

print(
    f"v0.115.0: {len(v115)} chunks, {len(set(r['document_id'] for r in v115))} unique doc_ids"
)
print(
    f"v0.165.0: {len(v165)} chunks, {len(set(r['document_id'] for r in v165))} unique doc_ids"
)

print(f"\nfirst 3 v0.165.0 doc_ids:")
for d in sorted(set(r["document_id"] for r in v165))[:3]:
    print(f"  {d}")

print(f"\nfirst 3 v0.115.0 doc_ids:")
for d in sorted(set(r["document_id"] for r in v115))[:3]:
    print(f"  {d}")

# Check actual file counts on disk
for v, d in [("0.115.0", "fastapi-docs-0.115.0"), ("0.165.0", "fastapi-docs-0.165.0")]:
    p = ROOT / "corpus" / d
    if p.exists():
        n = len(list(p.rglob("*.md")))
        print(f"\nfiles on disk {v}: {n} .md under {p}")
    else:
        print(f"\nMISSING: {p}")
