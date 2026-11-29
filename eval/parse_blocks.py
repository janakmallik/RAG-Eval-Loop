#!/usr/bin/env python3
"""Print every block from parse_markdown_blocks for one file.

Usage:
    python3 eval/parse_blocks.py [relative-path-to-md]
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
print(f"total blocks: {len(blocks)}\n")
for i, (h, b) in enumerate(blocks):
    headings = [t for _, t in h]
    print(f"  [{i}] len={len(b)} headings={headings}")
    print(f"       body[:100]={b[:100]!r}")
    print()
