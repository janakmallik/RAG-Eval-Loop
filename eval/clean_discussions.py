#!/usr/bin/env python3
"""Clean discussions: drop answers shorter than MIN_ANSWER_CHARS."""
import json, os

SRC = os.path.expanduser("~/RAG-Eval-Loop/corpus/raw-discussions/discussions.jsonl")
DST = os.path.expanduser("~/RAG-Eval-Loop/corpus/discussions.jsonl")

MIN_ANSWER_CHARS = 20

rows = [json.loads(l) for l in open(SRC)]
kept, dropped = [], []
for r in rows:
    ans = r["answer"].strip()
    if len(ans) >= MIN_ANSWER_CHARS:
        kept.append(r)
    else:
        dropped.append(r)

with open(DST, "w") as f:
    for r in kept:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"source:  {len(rows)}")
print(f"kept:    {len(kept)}")
print(f"dropped: {len(dropped)}")
print(f"output:  {DST}")
