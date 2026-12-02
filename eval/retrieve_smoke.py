#!/usr/bin/env python3
"""Smoke test: run 4 retrieval configs on 3 golden questions, print side-by-side.

Configs:
  1. dense-only
  2. sparse-only (BM25)
  3. dense + sparse + RRF
  4. dense + sparse + RRF + reranker

For each question, print top-5 chunk_ids with their headings so you can
eyeball whether the pipeline is finding the right material.
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieve import Retriever


def _fmt_results(results: list[dict], k: int = 5) -> str:
    lines = []
    for i, r in enumerate(results[:k], 1):
        score = r.get("rerank_score")
        if score is None:
            score = r.get("rrf_score")
        if score is None:
            score = r.get("dense_score") or r.get("sparse_score") or 0.0
        heading = (r.get("heading") or "")[:70]
        lines.append(f"    {i}. [{score:.4f}] {r['chunk_id'][:60]}")
        lines.append(f"       {heading}")
    return "\n".join(lines)


def main():
    qfile = ROOT / "golden_set" / "questions.yaml"
    data = yaml.safe_load(open(qfile))
    questions = data["questions"]

    # Test 3 questions: one single-hop, one multi-hop, one unanswerable
    test_ids = ["q001", "q010", "q004"]
    test_qs = [q for q in questions if q["id"] in test_ids]

    print("[smoke] initializing retriever (loads BGE-M3 + reranker)...")
    retriever = Retriever(use_reranker=True)
    print()

    try:
        for q in test_qs:
            qid = q["id"]
            qtext = q["question"]
            qtype = q["question_type"]
            print("=" * 72)
            print(f"{qid} ({qtype}): {qtext}")
            print("=" * 72)

            # 1. Dense only
            dense = retriever.dense_search(qtext, k=5)
            dense_results = [
                {
                    "chunk_id": cid,
                    "heading": retriever.chunks_by_id.get(cid, {}).get("heading", ""),
                    "dense_score": s,
                }
                for cid, s in dense
            ]
            print("\n  DENSE-ONLY:")
            print(_fmt_results(dense_results))

            # 2. Sparse only
            sparse = retriever.sparse_search(qtext, k=5)
            sparse_results = [
                {
                    "chunk_id": cid,
                    "heading": retriever.chunks_by_id.get(cid, {}).get("heading", ""),
                    "sparse_score": s,
                }
                for cid, s in sparse
            ]
            print("\n  SPARSE-ONLY (BM25):")
            print(_fmt_results(sparse_results))

            # 3. Hybrid RRF
            hybrid = retriever.retrieve(qtext, k_final=5, rerank=False)
            print("\n  HYBRID (RRF):")
            print(_fmt_results(hybrid))

            # 4. Hybrid + reranker
            full = retriever.retrieve(qtext, k_final=5, rerank=True)
            print("\n  HYBRID + RERANKER:")
            print(_fmt_results(full))

            print()
    finally:
        retriever.close()


if __name__ == "__main__":
    sys.exit(main())
