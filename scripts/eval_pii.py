"""Step 15 — Measure PII redaction on eval/pii_cases.jsonl.

  Recall    : of all PII values in the cases, how many were masked   (target >= 95%)
  Precision : of all masks we applied, how many were real PII        (false alarms hurt answers)
  Clean pass: negative cases (law numbers, amounts...) left untouched

Run:  uv run python scripts/eval_pii.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.security.pii import redact  # noqa: E402

CASES = Path("eval/pii_cases.jsonl")


def main() -> None:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines()]
    tp = fp = fn = 0
    per_type: Counter = Counter()
    per_type_hit: Counter = Counter()
    failures = []

    for case in cases:
        found = Counter(entity for entity, _ in redact(case["text"]).found)
        expected = Counter(case["expected"])
        hit = found & expected                      # matched per entity type
        tp += sum(hit.values())
        fp += sum((found - expected).values())
        fn += sum((expected - found).values())
        per_type.update(expected)
        per_type_hit.update(hit)
        if found != expected:
            failures.append((case["id"], case["text"], dict(expected), dict(found)))

    negatives = [c for c in cases if not c["expected"]]
    clean = sum(1 for c in negatives if not redact(c["text"]).found)

    print(f"\n=== PII redaction: {len(cases)} cases ===")
    print(f"Recall     {tp / max(tp + fn, 1):6.1%}   ({tp}/{tp + fn} PII values masked)")
    print(f"Precision  {tp / max(tp + fp, 1):6.1%}   ({fp} false alarm(s))")
    print(f"Clean pass {clean}/{len(negatives)} negative cases untouched\n")
    for entity in sorted(per_type):
        print(f"  {entity:<17} {per_type_hit[entity]}/{per_type[entity]}")
    if failures:
        print("\nMismatches:")
        for cid, text, exp, got in failures:
            print(f"  {cid}: expected {exp} got {got}\n        {text}")


if __name__ == "__main__":
    main()
