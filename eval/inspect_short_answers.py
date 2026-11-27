#!/usr/bin/env python3
"""Inspect the shortest answers to decide on a quality filter threshold."""
import json, os

path = os.path.expanduser("~/RAG-Eval-Loop/corpus/raw-discussions/discussions.jsonl")
rows = [json.loads(l) for l in open(path)]
rows.sort(key=lambda r: len(r["answer"]))

print(f"=== 15 shortest answers (out of {len(rows)}) ===\n")
for r in rows[:15]:
    print(f"#{r['number']} ({len(r['answer'])} chars): {r['title'][:65]}")
    print(f"  answer: {r['answer']!r}")
    print()

print("=== distribution ===")
buckets = {"<20": 0, "20-49": 0, "50-199": 0, "200-499": 0, "500+": 0}
for r in rows:
    n = len(r["answer"])
    if n < 20: buckets["<20"] += 1
    elif n < 50: buckets["20-49"] += 1
    elif n < 200: buckets["50-199"] += 1
    elif n < 500: buckets["200-499"] += 1
    else: buckets["500+"] += 1
for k, v in buckets.items():
    print(f"  {k:>8}: {v}")
