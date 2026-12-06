"""Step 7 — Ask Isnad a question and get a cited answer.

Run:
  uv run python scripts/ask.py "كم مدة الإجازة السنوية للعامل؟"
  uv run python scripts/ask.py "ما هي فترة الاختبار للموظف في الحكومة الاتحادية؟"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.generation.answerer import answer_question  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit('Usage: python scripts/ask.py "your question"')
    result = answer_question(" ".join(sys.argv[1:]))

    print(f"\nQ: {result.question}\n")
    print(result.text)
    print("\n" + "-" * 70 + f"\nModel: {result.model}\nSources cited:")
    if not result.citations:
        print("  (none)")
    for c in result.citations:
        pages = f"p.{c.page_start}" if c.page_start == c.page_end else f"p.{c.page_start}-{c.page_end}"
        print(f"  [{c.number}] {c.source_file}, {pages} — {' > '.join(c.headings) or '-'}")


if __name__ == "__main__":
    main()
