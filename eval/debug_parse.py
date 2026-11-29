#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chunk import parse_markdown_blocks, strip_frontmatter

p = Path.home() / "RAG-Eval-Loop/corpus/fastapi-docs-0.165.0/docs/advanced/dataclasses.md"
text = p.read_text(encoding="utf-8", errors="replace")
print(f"file size: {len(text)}")
print(f"starts with '---': {text.startswith('---')}")
print(f"first 200 chars: {text[:200]!r}")
text2 = strip_frontmatter(text)
print(f"after strip: {len(text2)} chars (was {len(text)})")
blocks = list(parse_markdown_blocks(text2))
print(f"blocks: {len(blocks)}")
for i, (h, b) in enumerate(blocks[:3]):
    print(f"  block {i}: heading={[t for _, t in h] if h else []}, body={b[:80]!r}")
