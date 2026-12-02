#!/usr/bin/env python3
"""LLM-as-judge for faithfulness and answer correctness.

Reads eval/generation_results.json, judges each answer using DeepSeek.
Supports calibration mode: --calibrate runs only on the pairs in
eval/human_labels.yaml, computes Cohen's kappa and position-bias flip rate.

Usage:
    python3 eval/judge.py              # judge all 15
    python3 eval/judge.py --calibrate  # judge only human-labeled 25, compute kappa
"""

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate import _call_deepseek, _load_env_key

JUDGE_SYSTEM = """You are an evaluation judge. You will be given a QUESTION, RETRIEVED CHUNKS, and an ANSWER. Judge two things:

1. FAITHFULNESS: Is every claim in the ANSWER traceable to the RETRIEVED CHUNKS?
   - yes: every claim is supported by the chunks
   - no: at least one claim goes beyond the chunks

2. CORRECTNESS (only if GOLDEN_ANSWER is provided): Does the ANSWER semantically agree with the GOLDEN_ANSWER?
   - correct: answer says the same thing as golden
   - partial: answer covers some but not all
   - wrong: answer contradicts or misses the point

Respond in EXACTLY this format, no other text:
FAITHFULNESS: yes|no
CORRECTNESS: correct|partial|wrong|skip
REASON: <one sentence>"""


def _judge_one(api_key: str, q: dict) -> dict:
    chunks_text = "\n\n".join(
        f"[{c['chunk_id']}]\n{c['text']}" for c in q.get("retrieved_chunks", [])
    )
    golden = (
        q.get("golden_answer") or "(no golden answer — correctness will be skipped)"
    )

    user = (
        f"QUESTION: {q['query']}\n\n"
        f"RETRIEVED CHUNKS:\n{chunks_text}\n\n"
        f"ANSWER:\n{q['answer']}\n\n"
        f"GOLDEN_ANSWER:\n{golden}"
    )
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": user},
    ]
    raw = _call_deepseek(api_key, messages)

    faith = None
    correct = None
    reason = ""
    for line in raw.splitlines():
        if line.startswith("FAITHFULNESS:"):
            val = line.split(":", 1)[1].strip().lower()
            faith = val == "yes"
        elif line.startswith("CORRECTNESS:"):
            val = line.split(":", 1)[1].strip().lower()
            correct = None if val == "skip" else val
        elif line.startswith("REASON:"):
            reason = line.split(":", 1)[1].strip()
    return {"faithfulness": faith, "correctness": correct, "reason": reason, "raw": raw}


def _judge_swap(api_key: str, q: dict) -> dict:
    """Swap the order of two answers to detect position bias.

    In calibrate mode, we run each pair twice with the same content — the
    "swap" here compares judge output when RETRIEVED CHUNKS order is reversed.
    If verdicts flip, position bias is present.
    """
    chunks = q.get("retrieved_chunks", [])
    swapped = {**q, "retrieved_chunks": list(reversed(chunks))}
    return _judge_one(api_key, swapped)


def cohens_kappa(human: list, judge: list) -> float:
    """Cohen's kappa for two label sequences (categorical).

    Coerces all labels to strings to handle YAML's yes/no → bool coercion.
    """
    if len(human) != len(judge) or not human:
        return 0.0
    human_s = [str(h) for h in human]
    judge_s = [str(j) for j in judge]
    labels = sorted(set(human_s) | set(judge_s))
    n = len(human_s)
    po = sum(1 for h, j in zip(human_s, judge_s) if h == j) / n
    pe = 0.0
    for lbl in labels:
        ph = human_s.count(lbl) / n
        pj = judge_s.count(lbl) / n
        pe += ph * pj
    if pe == 1.0:
        return 1.0
    return (po - pe) / (1.0 - pe)


def main(calibrate: bool) -> int:
    api_key = _load_env_key()

    gen_file = ROOT / "eval" / "generation_results.json"
    if not gen_file.exists():
        print(f"Missing {gen_file}. Run eval/generate.py first.")
        return 1
    data = json.loads(gen_file.read_text())["results"]

    if calibrate:
        labels_file = ROOT / "eval" / "human_labels.yaml"
        if not labels_file.exists():
            print(f"Missing {labels_file}. Create it first (see template).")
            return 1
        labels = yaml.safe_load(open(labels_file))["labels"]
        label_map = {lbl["id"]: lbl for lbl in labels}
        target = [r for r in data if r["id"] in label_map]
        print(f"[judge] calibrate mode: {len(target)} labeled pairs")
    else:
        target = data
        print(f"[judge] full mode: {len(target)} questions")

    judged = []
    for i, q in enumerate(target, 1):
        print(f"[judge] {i}/{len(target)} {q['id']}...")
        j = _judge_one(api_key, q)
        j["id"] = q["id"]

        if calibrate:
            j2 = _judge_swap(api_key, q)
            j["swap_faithfulness"] = j2["faithfulness"]
            j["swap_flipped"] = j["faithfulness"] != j2["faithfulness"]

        judged.append(j)

    # Save
    out_file = (
        ROOT
        / "eval"
        / ("judge_calibration.json" if calibrate else "judge_results.json")
    )
    out_file.write_text(json.dumps(judged, indent=2))
    print(f"\n[judge] results → {out_file}")

    if calibrate:
        # Kappa on faithfulness
        human_f = [
            "yes" if label_map[j["id"]]["faithfulness"] else "no" for j in judged
        ]
        judge_f = ["yes" if j["faithfulness"] else "no" for j in judged]
        kappa_f = cohens_kappa(human_f, judge_f)

        # Kappa on correctness (only those with golden labels)
        human_c = [
            label_map[j["id"]]["correctness"]
            for j in judged
            if label_map[j["id"]].get("correctness")
        ]
        judge_c = [
            j["correctness"] for j in judged if label_map[j["id"]].get("correctness")
        ]
        judge_c = [c if c is not None else "skip" for c in judge_c]
        kappa_c = cohens_kappa(human_c, judge_c) if human_c else None

        # Position bias
        flips = sum(1 for j in judged if j["swap_flipped"])
        flip_rate = flips / len(judged)

        print("\n" + "=" * 60)
        print("CALIBRATION RESULTS")
        print("=" * 60)
        print(f"  faithfulness kappa:   {kappa_f:.3f}")
        if kappa_c is not None:
            print(f"  correctness kappa:    {kappa_c:.3f}")
        print(f"  position flip rate:   {flip_rate:.3f}  ({flips}/{len(judged)})")

        # Disagreement breakdown
        disagree_f = [
            (
                j["id"],
                label_map[j["id"]]["faithfulness"],
                "yes" if j["faithfulness"] else "no",
            )
            for j in judged
            if (label_map[j["id"]]["faithfulness"] == "yes") != j["faithfulness"]
        ]
        if disagree_f:
            print(f"\n  faithfulness disagreements ({len(disagree_f)}):")
            for qid, h, j in disagree_f:
                print(f"    {qid}: human={h}, judge={j}")

    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--calibrate", action="store_true")
    args = p.parse_args()
    sys.exit(main(args.calibrate))
