"""Create a small FICTIONAL confidential policy for the access-control demo.

Run:  uv run python scripts/make_demo_docs.py
Upload it as nile_admin with access_level = 3 (admins only).
"""
from __future__ import annotations

from pathlib import Path

import pymupdf

OUT = Path("data/raw/nile_manager_compensation.pdf")

TEXT = """NILE CO. (FICTIONAL COMPANY) - CONFIDENTIAL
Manager Compensation Policy - Version 2026.1

Article 1: Scope
This policy applies to employees holding a manager grade (M1 to M3) at Nile Co.

Article 2: Annual Performance Bonus
Managers are eligible for an annual performance bonus of up to 20% of their annual
basic salary. The bonus is paid in March, based on the previous year's rating.

Article 3: Car Allowance
Managers at grade M2 and above receive a monthly car allowance of 4,500 EGP.

Article 4: Retention Shares
Managers who complete three full years of service receive a one-time grant of
150 company shares, vesting over two years.

This document is fictional and was created only to demonstrate access control in Isnad."""


def main() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(60, 60, 540, 780), TEXT, fontsize=11, fontname="helv")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"Created {OUT}")


if __name__ == "__main__":
    main()
