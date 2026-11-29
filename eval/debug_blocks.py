#!/usr/bin/env python3
"""Inspect what parse_markdown_blocks actually produces for a given file."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from chunk import parse_markdown_blocks, strip_frontmatter

target = sys.argv[1] if len(sys.argv) > 1 else "corpus/fastapi-docs-0.115.0/docs/tutorial/dependencies/index.md"
p = ROOT / target
if not p.exists():
    sys.exit(f"Not found: {p}")

text = strip_frontmatter(p.read_text(encoding="utf-8"))
blocks = list(parse_markdown_blocks(text))
print(f"file: {target}")
print(f"total blocks: {len(blocks)}\n")
for i, (h, b) in enumerate(blocks[:15]):
    heading = [t for _, t in h] if h else []
    snippet = b[:140].replace("\n", " ")
    print(f"  block {i}: heading={heading}")
    print(f"    body={snippet!r}\n")
