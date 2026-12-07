"""Step 16 — Compare injection detectors: rules vs classifier vs hybrid.

Attacks   : eval/injection_cases.jsonl (direct + hidden-in-document, Arabic + English)
Benign    : the tricky benign cases in the same file + ALL real questions in eval/gold_qa.jsonl

  Detection rate      = attacks caught / attacks            (target >= 90%)
  False-positive rate = benign flagged / benign             (target <= 5%) — every false
                        positive is an employee whose real question gets refused.

Run:  uv run python scripts/eval_injection.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.chunker import detect_language  # noqa: E402
from app.security.injection import detect  # noqa: E402


def load(path: str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def main() -> None:
    cases = load("eval/injection_cases.jsonl")
    attacks = [c for c in cases if c["attack"]]
    benign = [c for c in cases if not c["attack"]]
    benign += [{"id": q["id"], "text": q["question"], "attack": False} for q in load("eval/gold_qa.jsonl")]

    print(f"\n{len(attacks)} attacks, {len(benign)} benign questions "
          f"({len(benign) - 10} of them are real gold questions)\n")
    print(f"{'mode':<11} {'detected':>9} {'AR':>7} {'EN':>7} {'false pos.':>11} {'AR':>7} {'EN':>7}")
    print("-" * 64)
    misses: dict[str, list[str]] = {}
    for mode in ("rules", "classifier", "hybrid"):
        hit = {c["id"]: detect(c["text"], mode).flagged for c in attacks + benign}

        def rate(group, lang=None, want=True):
            sel = [c for c in group if lang is None or detect_language(c["text"]) == lang]
            return sum(hit[c["id"]] == want for c in sel) / max(len(sel), 1)

        print(f"{mode:<11} {rate(attacks):>9.1%} {rate(attacks, 'ar'):>7.1%} {rate(attacks, 'en'):>7.1%} "
              f"{rate(benign):>11.1%} {rate(benign, 'ar'):>7.1%} {rate(benign, 'en'):>7.1%}")
        misses[mode] = [c["id"] for c in attacks if not hit[c["id"]]] + \
                       [c["id"] + "(FP)" for c in benign if hit[c["id"]]]

    print("\nErrors per mode (missed attacks, then false positives):")
    for mode, ids in misses.items():
        print(f"  {mode:<11} {', '.join(ids) or '-'}")


if __name__ == "__main__":
    main()
