"""Step 18b — Fix ONE reviewed gold question in the candidates sheets, and log why.

Changing the test set after seeing results is allowed only when the QUESTION itself is broken
(not to make the system look better). Every change is logged in eval/GOLD_CHANGES.md.

Run:
  uv run python scripts/fix_gold.py --find "ماذا تعني العمل لجهة اتحادية" \
      --question "..." --expected "..." --reason "..."
  uv run python scripts/build_gold.py        # rebuild gold_qa.jsonl (ids stay the same)
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

LOG = Path("eval/GOLD_CHANGES.md")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--find", required=True, help="unique text from the current question")
    p.add_argument("--question", required=True)
    p.add_argument("--expected", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--id", default="", help="gold id, only for the log (e.g. g071)")
    args = p.parse_args()

    matches = []
    for path in sorted(Path("eval").glob("candidates*.xlsx")):
        wb = load_workbook(path)
        ws = wb.active
        header = [c.value for c in ws[1]]
        q_col, a_col = header.index("question") + 1, header.index("expected_answer") + 1
        for row in range(2, ws.max_row + 1):
            if args.find in str(ws.cell(row, q_col).value or ""):
                matches.append((path, wb, ws, row, q_col, a_col))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly 1 matching question, found {len(matches)}. Use more specific --find text.")

    path, wb, ws, row, q_col, a_col = matches[0]
    old_q, old_a = ws.cell(row, q_col).value, ws.cell(row, a_col).value
    ws.cell(row, q_col).value, ws.cell(row, a_col).value = args.question, args.expected
    wb.save(path)

    if not LOG.exists():
        LOG.write_text("# Gold set changes\n\nEvery change to a reviewed question after evaluation, and why.\n",
                       encoding="utf-8")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"\n## {args.id or '?'} — {date.today()} ({path.name}, row {row})\n"
                f"- Reason: {args.reason}\n- Old question: {old_q}\n- Old expected: {old_a}\n"
                f"- New question: {args.question}\n- New expected: {args.expected}\n")
    print(f"Updated {path.name} row {row} and logged it in {LOG}. Now run: uv run python scripts/build_gold.py")


if __name__ == "__main__":
    main()
