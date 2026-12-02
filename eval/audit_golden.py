#!/usr/bin/env python3
"""Audit golden-set questions whose supporting_chunk_ids don't appear in top-10.

For each question with recall@5 = 0 across all configs, print:
  - The question
  - The recorded supporting chunk(s) with their full text (truncated)
  - Top-10 from RRF + Reranker with chunk_id, heading, first 200 chars

Purpose: let a human decide per question:
  - FIX:        replace supporting_chunk_id with a chunk that actually appears and contains the answer
  - REPLACE:    write a new question the corpus can support
  - UNANSWERABLE: mark as unanswerable

Usage:
    python3 eval/audit_golden.py
    python3 eval/audit_golden.py --output eval/audit_report.json
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieve import Retriever

PREVIEW_CHARS = 200


def _short(s: str, n: int = PREVIEW_CHARS) -> str:
    s = s.replace("\n", " ").strip()
    return s[:n] + ("..." if len(s) > n else "")


def audit_question(
    retriever: Retriever,
    q: dict,
) -> dict:
    qid = q["id"]
    qtext = q["question"]
    supporting = q["supporting_chunk_ids"]

    # Full text of recorded supporting chunks
    supporting_data = []
    for cid in supporting:
        c = retriever.chunks_by_id.get(cid)
        if c is None:
            supporting_data.append(
                {"chunk_id": cid, "found": False, "heading": "", "text": ""}
            )
        else:
            supporting_data.append(
                {
                    "chunk_id": cid,
                    "found": True,
                    "heading": c.get("heading", ""),
                    "source_path": c.get("source_path", ""),
                    "version": c.get("version", ""),
                    "text": c.get("text", ""),
                }
            )

    # Top-10 from RRF + Reranker
    results = retriever.retrieve(qtext, k_final=10, rerank=True)
    top10 = [
        {
            "rank": i,
            "chunk_id": r["chunk_id"],
            "heading": r["heading"],
            "source_path": r["source_path"],
            "version": r["version"],
            "rerank_score": r.get("rerank_score"),
            "text": r["text"],
        }
        for i, r in enumerate(results, start=1)
    ]

    # Which supporting chunk_ids appear in top-10?
    top10_ids = {t["chunk_id"] for t in top10}
    hits = [cid for cid in supporting if cid in top10_ids]

    return {
        "id": qid,
        "question": qtext,
        "question_type": q["question_type"],
        "supporting": supporting_data,
        "supporting_hits_in_top10": hits,
        "top10": top10,
    }


def print_report(report: dict) -> None:
    print("\n" + "=" * 80)
    print(f"{report['id']} ({report['question_type']}): {report['question']}")
    print("=" * 80)

    print("\nRECORDED SUPPORTING CHUNKS:")
    for s in report["supporting"]:
        print(f"\n  chunk_id: {s['chunk_id']}")
        if not s["found"]:
            print("  ✗ NOT FOUND IN chunks.jsonl")
            continue
        print(f"  heading: {s['heading']}")
        print(f"  source:  {s['source_path']} [{s['version']}]")
        print(f"  text:    {_short(s['text'], 300)!r}")

    if report["supporting_hits_in_top10"]:
        print(f"\n  ✓ HIT: {report['supporting_hits_in_top10']} appear in top-10")
    else:
        print(f"\n  ✗ MISS: none of the supporting chunks appear in top-10")

    print("\nTOP-10 FROM RRF + RERANKER:")
    for t in report["top10"]:
        score = t["rerank_score"] or 0.0
        marker = (
            " [SUPPORTING]"
            if t["chunk_id"] in {s["chunk_id"] for s in report["supporting"]}
            else ""
        )
        print(f"\n  [{t['rank']}] score={score:.4f}{marker}")
        print(f"      chunk_id: {t['chunk_id']}")
        print(f"      heading:  {t['heading'][:80]}")
        print(f"      source:   {t['source_path']} [{t['version']}]")
        print(f"      text:     {_short(t['text'])!r}")


def main(output: Path | None = None) -> int:
    qfile = ROOT / "golden_set" / "questions.yaml"
    questions = yaml.safe_load(open(qfile))["questions"]

    # Determine which questions scored 0 on all configs in the last eval
    results_file = ROOT / "eval" / "results_retrieval.json"
    zero_qids = []
    if results_file.exists():
        data = json.loads(results_file.read_text())
        per_q = data["per_question"]
        # qids present in every config with recall@5 == 0
        all_qids = set()
        for cfg_data in per_q.values():
            all_qids.update(cfg_data.keys())
        for qid in all_qids:
            if all(
                per_q[cfg][qid]["recall@5"] == 0.0 for cfg in per_q if qid in per_q[cfg]
            ):
                zero_qids.append(qid)
        zero_qids.sort()
        print(f"[audit] {len(zero_qids)} zero-scoring questions: {zero_qids}")
    else:
        print(
            "[audit] results_retrieval.json not found — auditing all answerable questions"
        )
        zero_qids = [q["id"] for q in questions if q["answerable"]]

    target_qs = [q for q in questions if q["id"] in zero_qids]

    print("[audit] initializing retriever...", file=sys.stderr)
    retriever = Retriever(use_reranker=True)
    print("[audit] retriever ready", file=sys.stderr)

    reports = []
    try:
        for q in target_qs:
            r = audit_question(retriever, q)
            reports.append(r)
            print_report(r)
    finally:
        retriever.close()

    # Summary of decisions needed
    print("\n" + "=" * 80)
    print("SUMMARY — decisions needed")
    print("=" * 80)
    for r in reports:
        status = "HIT" if r["supporting_hits_in_top10"] else "MISS"
        print(f"  {r['id']:6s}  {status}  {len(r['supporting'])} supporting chunk(s)")

    if output is not None:
        # Trim text to keep file small
        slim = []
        for r in reports:
            slim.append(
                {
                    "id": r["id"],
                    "question": r["question"],
                    "question_type": r["question_type"],
                    "supporting": [
                        {**s, "text": _short(s["text"])} for s in r["supporting"]
                    ],
                    "supporting_hits_in_top10": r["supporting_hits_in_top10"],
                    "top10": [{**t, "text": _short(t["text"])} for t in r["top10"]],
                }
            )
        output.write_text(json.dumps(slim, indent=2))
        print(f"\n[audit] report written to {output}")

    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--output", type=Path, default=None, help="write JSON report to this path"
    )
    args = p.parse_args()
    sys.exit(main(output=args.output))
