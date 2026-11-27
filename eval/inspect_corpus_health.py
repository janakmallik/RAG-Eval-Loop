#!/usr/bin/env python3
import json, random

rows = [json.loads(l) for l in open("corpus/discussions.jsonl")]
numbers = [r["number"] for r in rows]

print(f"entries: {len(rows)}")
print(f"unique IDs: {len(set(numbers))}")
print(f"duplicate IDs: {len(numbers) - len(set(numbers))}")
print(f"empty answers: {sum(not r['answer'].strip() for r in rows)}")
print(f"answer >= 100 chars: {sum(len(r['answer']) >= 100 for r in rows)}")
print(f"answer >= 500 chars: {sum(len(r['answer']) >= 500 for r in rows)}")
print(f"answer contains #NNN: {sum('#' in r['answer'] for r in rows)}")
print(f"with comments: {sum(bool(r.get('comments')) for r in rows)}")

print("\n=== 5 deterministic samples ===")
random.seed(42)

for r in random.sample(rows, min(5, len(rows))):
    print(f"\n#{r['number']}: {r['title'][:70]}")
    print(f"({len(r['answer'])} chars): {r['answer'][:200]!r}")
