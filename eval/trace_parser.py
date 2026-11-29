#!/usr/bin/env python3
"""Trace the parser line-by-line for a given file."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from chunk import FENCE_OPEN, HEADING, is_fence_close, strip_frontmatter

target = sys.argv[1]
p = ROOT / target
text = strip_frontmatter(p.read_text(encoding="utf-8"))
lines = text.split("\n")

in_fence = False
fence_marker = ""
for i, ln in enumerate(lines[:120]):
    tag = ""
    if not in_fence:
        if ln.strip().startswith(("////", "{*", "{!>")):
            tag = "SKIP-STRUCT"
        else:
            m = FENCE_OPEN.match(ln)
            if m:
                tag = f"OPEN({m.group(2)[:3]})"
                in_fence = True
                fence_marker = m.group(2)[:3]
            elif HEADING.match(ln):
                tag = "HEADING"
    else:
        if is_fence_close(ln, fence_marker):
            tag = f"CLOSE({fence_marker})"
            in_fence = False
            fence_marker = ""
        else:
            tag = "in-fence"
    print(f"{i:3d} [{tag:12s}] {ln[:80]!r}")
