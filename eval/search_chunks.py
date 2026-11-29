#!/usr/bin/env python3
"""Search chunks by keyword. Usage: python3 eval/search_chunks.py "keyword one" "keyword two" """

import json
import sys
from pathlib import Path

if len(sys.argv) < 2:
    sys.exit("Usage: python3 eval/search_chunks.py <term1> [term2] ...")

terms = [t.lower() for t in sys.argv[1:]]
ROOT = Path(__file__).resolve().parents[1]
rows = [json.loads(l) for l in open(ROOT / "corpus/chunks.jsonl")]

hits = [r for r in rows if all(t in r["text"].lower() for t in terms)][:8]
if not hits:
    print(f"No chunks contain all of: {terms}")
    sys.exit(0)

for r in hits:
    print(f"{r['chunk_id']}  [{r['version']}] {r['source_path']}")
    print(f"  heading: {r['heading']}")
    print(f"  text: {r['text'][:200]!r}")
    print()
