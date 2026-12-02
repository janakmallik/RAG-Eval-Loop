#!/usr/bin/env python3
"""Smoke-test Qdrant retrieval with a single question.

Usage:
    python3 eval/query_smoke.py
    python3 eval/query_smoke.py "custom question here"
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embedder import Embedder
from indexer import Indexer


def main(question: str, k: int = 5) -> int:
    emb = Embedder()
    idx = Indexer()
    try:
        print(f"collection count: {idx.count()}")

        qvec = emb.encode([question])[0]
        hits = idx.search(qvec, k=k)

        print(f"\nquery: {question}")
        print(f"top-{k} results:\n")
        for i, h in enumerate(hits, 1):
            score = h["score"]
            cid = h["chunk_id"]
            heading = h["payload"].get("heading", "")[:80]
            preview = h["payload"].get("text_preview", "")[:120]
            print(f"  [{i}] score={score:.4f}  {cid}")
            print(f"      heading: {heading}")
            print(f"      preview: {preview!r}")
            print()
    finally:
        idx.close()
    return 0


if __name__ == "__main__":
    q = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "How do you declare a dependency in FastAPI using Depends?"
    )
    sys.exit(main(q))
