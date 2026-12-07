"""Step 9b helper — Convert eval/candidates.csv into a clean Excel review sheet.

  * column A "keep" is yellow with a y/n dropdown
  * long texts wrap, header row is frozen, chunk text is next to the answer

Run:  uv run python scripts/review_sheet.py                       # eval/candidates.csv
      uv run python scripts/review_sheet.py eval/candidates_uae.csv
Then open the .xlsx in Excel, fill column A, save (keep .xlsx format).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


# column order for reviewing: decision first, then what you need to judge it
COLUMNS = [
    ("keep", 8), ("evidence_check", 14), ("question", 50), ("expected_answer", 45),
    ("evidence", 40), ("chunk_text", 80),
    ("source_file", 22), ("page_start", 8), ("page_end", 8), ("question_lang", 8),
    ("cross_lingual", 8), ("question_type", 12), ("chunk_lang", 8), ("chunk_id", 18),
]


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("eval/candidates.csv")
    out = src.with_suffix(".xlsx")
    if out.exists():
        sys.exit(f"{out} already exists — it may hold your review. Delete it first if you really want to rebuild it.")
    with src.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    wb = Workbook()
    ws = wb.active
    ws.title = "review"
    ws.append([name for name, _ in COLUMNS])

    for row in rows:
        ws.append([row.get(name, "") for name, _ in COLUMNS])

    header_fill = PatternFill("solid", fgColor="0F2A44")
    keep_fill = PatternFill("solid", fgColor="FFF2CC")
    for i, (name, width) in enumerate(COLUMNS, start=1):
        letter = ws.cell(row=1, column=i).column_letter
        ws.column_dimensions[letter].width = width
        head = ws.cell(row=1, column=i)
        head.font, head.fill = Font(bold=True, color="FFFFFF"), header_fill
    for r in range(2, ws.max_row + 1):
        ws.cell(row=r, column=1).fill = keep_fill
        for c in range(1, len(COLUMNS) + 1):
            ws.cell(row=r, column=c).alignment = Alignment(wrap_text=True, vertical="top")

    dropdown = DataValidation(type="list", formula1='"y,n"', allow_blank=True)
    ws.add_data_validation(dropdown)
    dropdown.add(f"A2:A{ws.max_row}")
    ws.freeze_panes = "B2"

    wb.save(out)
    print(f"{len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
