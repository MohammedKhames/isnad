"""Step 9c — Turn the reviewed CSV into the final gold set.

Reads   eval/candidates*.xlsx (rows you marked keep = y; a .csv is used if no .xlsx exists)
  +     eval/manual.csv       (questions you wrote by hand, optional)
Writes  eval/gold_qa.jsonl    (one test question per line, committed to Git)

Run:  uv run python scripts/build_gold.py
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

MANUAL = Path("eval/manual.csv")
GOLD = Path("eval/gold_qa.jsonl")


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    if path.suffix == ".xlsx":
        from openpyxl import load_workbook
        rows = list(load_workbook(path, read_only=True).active.iter_rows(values_only=True))
        header = [str(h) for h in rows[0]]
        return [{k: "" if v is None else str(v) for k, v in zip(header, r)} for r in rows[1:]]
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def to_item(row: dict, qid: str) -> dict:
    answerable = row.get("source_file", "").strip() != ""
    return {
        "id": qid,
        "question": row["question"].strip(),
        "expected_answer": row["expected_answer"].strip(),
        "question_lang": row["question_lang"].strip(),
        "question_type": row.get("question_type", "").strip() or ("fact" if answerable else "not_in_docs"),
        "cross_lingual": row.get("cross_lingual", "no").strip() == "yes",
        "answerable": answerable,
        # where the answer lives (empty for not_in_docs questions)
        "source_file": row.get("source_file", "").strip() or None,
        "pages": list(range(int(row["page_start"]), int(row["page_end"]) + 1)) if answerable else [],
        # the exact chunk the question was written from (empty for manual questions)
        "chunk_id": row.get("chunk_id", "").strip() or None,
    }


def main() -> None:
    kept = []
    for csv_path in sorted(Path("eval").glob("candidates*.csv")):
        source = csv_path.with_suffix(".xlsx") if csv_path.with_suffix(".xlsx").exists() else csv_path
        rows = [r for r in read_rows(source) if r.get("keep", "").strip().lower() in {"y", "yes"}]
        print(f"{source.name}: {len(rows)} kept")
        kept += rows
    manual = read_rows(MANUAL)
    items = [to_item(r, f"g{i:03d}") for i, r in enumerate(kept, start=1)]
    items += [to_item(r, f"m{i:03d}") for i, r in enumerate(manual, start=1)]

    with GOLD.open("w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print(f"{len(items)} questions -> {GOLD}  ({len(kept)} reviewed + {len(manual)} manual)")
    print("by language:     ", dict(Counter(i["question_lang"] for i in items)))
    print("cross-lingual:   ", sum(i["cross_lingual"] for i in items))
    print("not in documents:", sum(not i["answerable"] for i in items))
    print("by source file:  ", dict(Counter(i["source_file"] for i in items)))


if __name__ == "__main__":
    main()
