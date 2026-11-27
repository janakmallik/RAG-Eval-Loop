#!/usr/bin/env python3
import json
rows = [json.loads(l) for l in open("corpus/discussions.jsonl")]
border = sorted([r for r in rows if len(r["answer"].strip()) < 60], key=lambda r: len(r["answer"]))
print(f"{len(border)} entries with answer < 60 chars\n")
for r in border[:25]:
    preview = repr(r["answer"][:100])
    print(f"#{r['number']} ({len(r['answer'])} chars): {preview}")
