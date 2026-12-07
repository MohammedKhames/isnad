"""PII redaction: hide personal data before any text leaves the company (to the LLM).

Each recognizer = a regex that FINDS candidates + a validator that CONFIRMS them.
The validator is what keeps law numbers like "رقم 14 لسنة 2025" from being masked.

Supported: emails, Egyptian national IDs, UAE Emirates IDs, IBANs, payment cards,
Egyptian and UAE phone numbers. (Personal names need an Arabic NER model — out of scope.)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from app.ingestion.arabic import normalize_arabic

# Egyptian governorate codes used in national IDs (digits 8-9)
EG_GOVERNORATES = {"01", "02", "03", "04", "11", "12", "13", "14", "15", "16", "17", "18", "19",
                   "21", "22", "23", "24", "25", "26", "27", "28", "29", "31", "32", "33", "34", "35", "88"}


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _valid_eg_national_id(value: str) -> bool:
    """2/3 = century (1900s/2000s), then YYMMDD birth date, then governorate code."""
    d = _digits(value)
    if len(d) != 14 or d[0] not in "23":
        return False
    year = (1900 if d[0] == "2" else 2000) + int(d[1:3])
    try:
        date(year, int(d[3:5]), int(d[5:7]))
    except ValueError:
        return False
    return d[7:9] in EG_GOVERNORATES


def _luhn(value: str) -> bool:
    """Checksum used by every payment card number."""
    d = _digits(value)
    if not 13 <= len(d) <= 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(d)):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def _valid_iban(value: str) -> bool:
    """ISO 13616: move the first 4 chars to the end, letters -> numbers, result mod 97 must be 1."""
    s = re.sub(r"\s", "", value).upper()
    if not 15 <= len(s) <= 34:
        return False
    rearranged = s[4:] + s[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(numeric) % 97 == 1


@dataclass(frozen=True)
class Recognizer:
    entity: str
    pattern: re.Pattern
    validate: Callable[[str], bool] = lambda _: True


# Order matters: more specific / longer patterns first (an IBAN contains digit runs too).
RECOGNIZERS = [
    Recognizer("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    Recognizer("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b"), _valid_iban),
    Recognizer("UAE_EMIRATES_ID", re.compile(r"(?<!\d)784[-\s]?\d{4}[-\s]?\d{7}[-\s]?\d(?!\d)")),
    Recognizer("EG_NATIONAL_ID", re.compile(r"(?<!\d)[23]\d{13}(?!\d)"), _valid_eg_national_id),
    Recognizer("PAYMENT_CARD", re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"), _luhn),
    Recognizer("PHONE", re.compile(r"(?<![\d+])(?:(?:\+|00)20|0)?1[0125]\d{8}(?!\d)")),           # Egypt mobile
    Recognizer("PHONE", re.compile(r"(?<![\d+])(?:(?:\+|00)971|0)5[024568]\d{7}(?!\d)")),          # UAE mobile
]


@dataclass
class Redaction:
    text: str                                         # the safe text, with placeholders
    found: list[tuple[str, str]] = field(default_factory=list)   # (entity type, placeholder)

    @property
    def entity_types(self) -> list[str]:
        return sorted({entity for entity, _ in self.found})


def redact(text: str) -> Redaction:
    """Replace every confirmed PII value with a numbered placeholder, e.g. <PHONE_1>.

    The same value always gets the same placeholder inside one text, so the LLM can
    still understand sentences like "call <PHONE_1> or <PHONE_1>".
    """
    text = normalize_arabic(text)          # Arabic-Indic digits -> ASCII, so ٠١٠... is caught too
    spans: list[tuple[int, int, str]] = []
    for rec in RECOGNIZERS:
        for m in rec.pattern.finditer(text):
            overlaps = any(m.start() < end and start < m.end() for start, end, _ in spans)
            if not overlaps and rec.validate(m.group()):
                spans.append((m.start(), m.end(), rec.entity))

    placeholders: dict[str, str] = {}
    counters: dict[str, int] = {}
    found: list[tuple[str, str]] = []
    out, last = [], 0
    for start, end, entity in sorted(spans):
        value = re.sub(r"[\s-]", "", text[start:end])
        if value not in placeholders:
            counters[entity] = counters.get(entity, 0) + 1
            placeholders[value] = f"<{entity}_{counters[entity]}>"
            found.append((entity, placeholders[value]))
        out += [text[last:start], placeholders[value]]
        last = end
    out.append(text[last:])
    return Redaction(text="".join(out), found=found)
