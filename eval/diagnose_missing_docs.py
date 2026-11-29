#!/usr/bin/env python3
"""Find which doc files produced zero chunks."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rows = [json.loads(l) for l in open(ROOT / "corpus/chunks.jsonl")]
produced_ids = {r["document_id"] for r in rows if r["source_type"] == "doc"}

sys.path.insert(0, str(ROOT / "src"))
from chunk import slug, stable_id, parse_markdown_blocks, pack_blocks

for version, dirname in [("0.115.0", "fastapi-docs-0.115.0"), ("0.165.0", "fastapi-docs-0.165.0")]:
    docdir = ROOT / "corpus" / dirname / "docs"
    missing = []
    for md in sorted(docdir.rglob("*.md")):
        rel = md.relative_to(docdir)
        readable = slug(rel.with_suffix("").as_posix())
        hashed = stable_id("", rel.as_posix())
        doc_id = f"fastapi_{version.replace('.', '')}_{readable}_{hashed}"
        if doc_id not in produced_ids:
            text = md.read_text(encoding="utf-8", errors="replace")
            blocks = list(parse_markdown_blocks(text))
            n_blocks = sum(1 for h, b in blocks if b.strip())
            missing.append((str(rel), len(text), len(blocks), n_blocks))
    print(f"\n=== {version}: {len(missing)} files produced zero chunks ===")
    for rel, size, blocks_total, blocks_nonempty in missing[:20]:
        print(f"  {rel}: {size} bytes, {blocks_total} blocks ({blocks_nonempty} nonempty)")
