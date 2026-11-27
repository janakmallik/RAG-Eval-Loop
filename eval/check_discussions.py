#!/usr/bin/env python3
import json, sys, os

path = os.path.expanduser("~/RAG-Eval-Loop/corpus/raw-discussions/discussions.jsonl")
if not os.path.exists(path):
    sys.exit(f"Not found: {path}")

rows = [json.loads(l) for l in open(path)]
print("total:", len(rows))
print("date range:", min(r["created_at"] for r in rows), "→", max(r["created_at"] for r in rows))
print("with answer body:", sum(1 for r in rows if r["answer"].strip()))
print("avg answer chars:", int(sum(len(r["answer"]) for r in rows) / len(rows)))
print("min answer chars:", min(len(r["answer"]) for r in rows))
print("max answer chars:", max(len(r["answer"]) for r in rows))

print("\nfirst 10 titles:")
for r in rows[:10]:
    print(f" - #{r['number']:>5}  {r['created_at'][:10]}  {r['title'][:70]}")

print("\nlast 5 titles:")
for r in rows[-5:]:
    print(f" - #{r['number']:>5}  {r['created_at'][:10]}  {r['title'][:70]}")
