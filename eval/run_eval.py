#!/usr/bin/env python3
"""Retrieval evaluation harness.

Runs all golden-set questions against 4 retrieval configurations and
computes Recall@5, Recall@10, MRR per config.

Usage:
    python3 eval/run_eval.py
    python3 eval/run_eval.py --output results.json
    python3 eval/run_eval.py --quiet

Metric definitions:
  - Recall@k: fraction of supporting chunks that appear in top-k, averaged
              across answerable questions. Multi-hop with 2 chunks can score
              0, 0.5, or 1.0.
  - MRR:      mean reciprocal rank of the FIRST supporting chunk that appears
              in top-10. If none appears, contributes 0.
  - Unanswerable questions are excluded from Recall/MRR (they test the
              generation layer's abstention, not retrieval).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieve import Retriever

# ---- Metric helpers ----


def recall_at_k(retrieved: list[str], supporting: list[str], k: int) -> float:
    """Fraction of supporting chunks in top-k. 0.0 if supporting is empty."""
    if not supporting:
        return 0.0
    top_k = set(retrieved[:k])
    hits = sum(1 for cid in supporting if cid in top_k)
    return hits / len(supporting)


def reciprocal_rank(retrieved: list[str], supporting: list[str], k: int = 10) -> float:
    """1 / rank of first supporting chunk in top-k. 0 if none found."""
    if not supporting:
        return 0.0
    top_k = retrieved[:k]
    for rank, cid in enumerate(top_k, start=1):
        if cid in supporting:
            return 1.0 / rank
    return 0.0


# ---- Config runners ----


def run_dense(retriever: Retriever, query: str, k: int = 10) -> list[str]:
    return [cid for cid, _ in retriever.dense_search(query, k=k)]


def run_bm25(retriever: Retriever, query: str, k: int = 10) -> list[str]:
    return [cid for cid, _ in retriever.sparse_search(query, k=k)]


def run_rrf(retriever: Retriever, query: str, k: int = 10) -> list[str]:
    results = retriever.retrieve(query, k_final=k, rerank=False)
    return [r["chunk_id"] for r in results]


def run_rrf_rerank(retriever: Retriever, query: str, k: int = 10) -> list[str]:
    results = retriever.retrieve(query, k_final=k, rerank=True)
    return [r["chunk_id"] for r in results]


CONFIGS = [
    ("Dense only", run_dense),
    ("BM25 only", run_bm25),
    ("RRF", run_rrf),
    ("RRF + Reranker", run_rrf_rerank),
]

# CI smoke mode: skip the reranker (CPU reranker is too slow for CI).
# Drops RRF+Reranker from CONFIGS, so CI gates only on dense/BM25/RRF.
if os.environ.get("CI_MODE") == "smoke":
    CONFIGS = [c for c in CONFIGS if c[0] != "RRF + Reranker"]


# ---- Main ----


def main(output: Path | None = None, quiet: bool = False) -> int:
    qfile = ROOT / "golden_set" / "questions.yaml"
    data = yaml.safe_load(open(qfile))
    questions = data["questions"]

    answerable = [q for q in questions if q["answerable"]]
    unanswerable = [q for q in questions if not q["answerable"]]

    print(
        f"[eval] {len(questions)} questions: "
        f"{len(answerable)} answerable, {len(unanswerable)} unanswerable"
    )

    print("[eval] initializing retriever...", file=sys.stderr)
    needs_reranker = any(name == "RRF + Reranker" for name, _ in CONFIGS)
    retriever = Retriever(use_reranker=needs_reranker)
    print(f"[eval] retriever ready (reranker={needs_reranker})", file=sys.stderr)

    # results[config_name][qid] = {"retrieved": [...], "recall@5": f, "recall@10": f, "rr": f}
    results: dict[str, dict] = {name: {} for name, _ in CONFIGS}

    t0 = time.time()
    try:
        for q in answerable:
            qid = q["id"]
            qtext = q["question"]
            supporting = q["supporting_chunk_ids"]

            if not quiet:
                print(f"\n[eval] {qid}: {qtext[:60]}...")

            for name, runner in CONFIGS:
                retrieved = runner(retriever, qtext, k=10)
                r5 = recall_at_k(retrieved, supporting, 5)
                r10 = recall_at_k(retrieved, supporting, 10)
                rr = reciprocal_rank(retrieved, supporting, k=10)
                results[name][qid] = {
                    "retrieved_top10": retrieved,
                    "supporting": supporting,
                    "recall@5": r5,
                    "recall@10": r10,
                    "rr": rr,
                }
                if not quiet:
                    print(f"  {name:20s} r@5={r5:.2f}  r@10={r10:.2f}  rr={rr:.2f}")
    finally:
        retriever.close()

    # Aggregate
    aggregate = {}
    for name, _ in CONFIGS:
        n = len(results[name])
        if n == 0:
            continue
        avg_r5 = sum(r["recall@5"] for r in results[name].values()) / n
        avg_r10 = sum(r["recall@10"] for r in results[name].values()) / n
        avg_rr = sum(r["rr"] for r in results[name].values()) / n
        aggregate[name] = {
            "n": n,
            "recall@5": round(avg_r5, 4),
            "recall@10": round(avg_r10, 4),
            "mrr": round(avg_rr, 4),
        }

    # Print table
    elapsed = time.time() - t0
    print(f"\n{'=' * 60}")
    print(f"RETRIEVAL RESULTS ({len(answerable)} answerable questions, {elapsed:.1f}s)")
    print(f"{'=' * 60}")
    print(f"{'Config':<20s} {'Recall@5':>10s} {'Recall@10':>11s} {'MRR':>8s}")
    print(f"{'-' * 20} {'-' * 10} {'-' * 11} {'-' * 8}")
    for name in [c[0] for c in CONFIGS]:
        if name not in aggregate:
            continue
        a = aggregate[name]
        print(
            f"{name:<20s} {a['recall@5']:>10.3f} "
            f"{a['recall@10']:>11.3f} {a['mrr']:>8.3f}"
        )

    # Per-question table (compact — one row per question, one column per config)
    print(f"\n{'=' * 60}")
    print("PER-QUESTION RECALL@5 (recall@10 in parens)")
    print(f"{'=' * 60}")
    header = f"{'Q':<6s}"
    for name, _ in CONFIGS:
        header += f" {name:>18s}"
    print(header)
    for q in answerable:
        qid = q["id"]
        row = f"{qid:<6s}"
        for name, _ in CONFIGS:
            r5 = results[name][qid]["recall@5"]
            r10 = results[name][qid]["recall@10"]
            row += f"  {r5:.2f} ({r10:.2f})       "
        print(row)

    if output is not None:
        out_data = {
            "questions": [q["id"] for q in answerable],
            "aggregate": aggregate,
            "per_question": {name: results[name] for name, _ in CONFIGS},
            "elapsed_sec": round(elapsed, 2),
        }
        output.write_text(json.dumps(out_data, indent=2))
        print(f"\n[eval] full results written to {output}")

    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--output", type=Path, default=None, help="write JSON results to this path"
    )
    p.add_argument("--quiet", action="store_true", help="suppress per-question output")
    args = p.parse_args()
    sys.exit(main(output=args.output, quiet=args.quiet))
