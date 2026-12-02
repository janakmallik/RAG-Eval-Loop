#!/usr/bin/env python3
"""Summarize eval/judge_results.json into aggregate faithfulness + correctness stats.

Usage:
    python3 eval/compute_judge_summary.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JUDGE_FILE = ROOT / "eval" / "judge_results.json"


def main():
    if not JUDGE_FILE.exists():
        raise SystemExit(f"Missing {JUDGE_FILE}. Run eval/judge.py first.")

    data = json.loads(JUDGE_FILE.read_text())
    n = len(data)

    faithful = sum(1 for r in data if r["faithfulness"])
    correct = [r for r in data if r["correctness"] == "correct"]
    partial = [r for r in data if r["correctness"] == "partial"]
    wrong = [r for r in data if r["correctness"] == "wrong"]
    skip = [r for r in data if r["correctness"] is None]
    non_skip = n - len(skip)

    print(f"faithfulness: {faithful}/{n} = {faithful / n:.3f}")
    print()
    print(f"correctness among non-skip ({non_skip}):")
    print(f"  correct: {len(correct)} ({len(correct) / non_skip:.3f})")
    print(f"  partial: {len(partial)} ({len(partial) / non_skip:.3f})")
    print(f"  wrong:   {len(wrong)} ({len(wrong) / non_skip:.3f})")
    print()
    print(f"skipped (unanswerable): {len(skip)}")
    print()
    print("per-question:")
    for r in data:
        f = "Y" if r["faithfulness"] else "N"
        c = r["correctness"] or "skip"
        print(f"  {r['id']}: faithful={f}  correctness={c}")


if __name__ == "__main__":
    main()
