#!/usr/bin/env python3
"""Run all golden-set questions through the Generator.

Saves full outputs to eval/generation_results.json for judge + human labels.
Computes cheap metrics: abstention_accuracy (unanswerable), citation_precision
(all — do citations exist in retrieved set?).

Usage:
    python3 eval/generate.py
    python3 eval/generate.py --output eval/generation_results.json
"""

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate import Generator


def main(output: Path) -> int:
    qfile = ROOT / "golden_set" / "questions.yaml"
    questions = yaml.safe_load(open(qfile))["questions"]
    print(f"[gen] {len(questions)} questions")

    print("[gen] initializing generator...", file=sys.stderr)
    gen = Generator(k_chunks=5)
    print("[gen] generator ready", file=sys.stderr)

    results = []
    t0 = time.time()
    try:
        for i, q in enumerate(questions, 1):
            qid = q["id"]
            print(f"[gen] {i}/{len(questions)} {qid}: {q['question'][:60]}...")
            try:
                out = gen.generate(q["question"])
                out["id"] = qid
                out["question_type"] = q["question_type"]
                out["answerable"] = q["answerable"]
                out["golden_answer"] = q.get("golden_answer")
                out["supporting_chunk_ids"] = q["supporting_chunk_ids"]
                results.append(out)
            except Exception as e:
                print(f"[gen] {qid} FAILED: {e}", file=sys.stderr)
                results.append(
                    {
                        "id": qid,
                        "query": q["question"],
                        "question_type": q["question_type"],
                        "answerable": q["answerable"],
                        "golden_answer": q.get("golden_answer"),
                        "supporting_chunk_ids": q["supporting_chunk_ids"],
                        "error": str(e),
                    }
                )
    finally:
        gen.close()

    elapsed = time.time() - t0

    # ---- Cheap metrics ----

    # Abstention accuracy on unanswerable questions
    unans = [r for r in results if not r.get("answerable", True) and "error" not in r]
    if unans:
        abstain_hits = sum(1 for r in unans if r["abstained"])
        abstention_acc = abstain_hits / len(unans)
    else:
        abstention_acc = None

    # Citation precision: what fraction of cited chunk_ids were actually in the retrieved set?
    total_cites = 0
    valid_cites = 0
    for r in results:
        if "error" in r or r.get("abstained"):
            continue
        retrieved = set(r.get("retrieved_chunk_ids", []))
        for c in r.get("citations", []):
            total_cites += 1
            if c in retrieved:
                valid_cites += 1
    citation_precision = valid_cites / total_cites if total_cites else None

    # Over-abstention: how many answerable questions incorrectly abstained?
    ans = [r for r in results if r.get("answerable", True) and "error" not in r]
    over_abstain = sum(1 for r in ans if r["abstained"]) / len(ans) if ans else None

    summary = {
        "n_questions": len(results),
        "n_errors": sum(1 for r in results if "error" in r),
        "abstention_accuracy": abstention_acc,
        "over_abstention_rate": over_abstain,
        "citation_precision": citation_precision,
        "n_citations_total": total_cites,
        "elapsed_sec": round(elapsed, 1),
    }

    print("\n" + "=" * 60)
    print("GENERATION SUMMARY")
    print("=" * 60)
    print(f"  questions:              {summary['n_questions']}")
    print(f"  errors:                 {summary['n_errors']}")
    if abstention_acc is not None:
        print(
            f"  abstention accuracy:    {abstention_acc:.3f}  (unanswerable questions)"
        )
    if over_abstain is not None:
        print(
            f"  over-abstention rate:   {over_abstain:.3f}  (answerable but abstained)"
        )
    if citation_precision is not None:
        print(
            f"  citation precision:     {citation_precision:.3f}  "
            f"({valid_cites}/{total_cites} cited chunk_ids are in retrieved set)"
        )
    print(f"  elapsed:                {elapsed:.1f}s")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"summary": summary, "results": results}, indent=2))
    print(f"\n[gen] full results → {output}")

    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--output",
        type=Path,
        default=ROOT / "eval" / "generation_results.json",
    )
    args = p.parse_args()
    sys.exit(main(args.output))
