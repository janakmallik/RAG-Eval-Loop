#!/usr/bin/env python3
"""Quick parser sanity check — no file writes, no chunking, just parse output.

Usage:
    python3 eval/sanity_parse.py [relative-path-to-md]

Default target: corpus/fastapi-docs-0.115.0/docs/tutorial/dependencies/index.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from chunk import parse_markdown_blocks, strip_frontmatter

target = sys.argv[1] if len(sys.argv) > 1 else (
    "corpus/fastapi-docs-0.115.0/docs/tutorial/dependencies/index.md"
)
p = ROOT / target
if not p.exists():
    sys.exit(f"Not found: {p}")

text = strip_frontmatter(p.read_text(encoding="utf-8"))
blocks = list(parse_markdown_blocks(text))

print(f"file: {target}")
print(f"blocks: {len(blocks)}\n")
for i, (h, b) in enumerate(blocks[:15]):
    headings = [t for _, t in h]
    body_preview = b[:120].replace("\n", " ")
    print(f"  [{i}] headings={headings}")
    print(f"       body={body_preview!r}")
    print()
