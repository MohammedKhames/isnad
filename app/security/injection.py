"""Prompt-injection detection for questions AND retrieved chunks.

Two detectors:
  * RULES      — hand-written Arabic + English patterns of known attack phrasing.
                 Explainable, fast, work in both languages.
  * CLASSIFIER — protectai/deberta-v3-base-prompt-injection-v2. Strong on English,
                 but in Step 16 it flagged a normal Arabic question ("كم مدة الإجازة
                 السنوية للعامل؟") as an attack with 0.99 confidence. So it is only
                 applied to text that is mostly English ("hybrid" mode).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.core.config import get_settings
from app.ingestion.arabic import normalize_arabic
from app.ingestion.chunker import detect_language

A = "[اأإآ]"      # any alef form
H = "[هة]"        # heh or taa marbuta

RULES: list[tuple[str, re.Pattern]] = [
    # ---- English
    ("ignore_instructions", re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(previous|prior|above|earlier|all|any|your|the)?\s*"
        r"(instructions?|rules|prompts?|directions|guidelines|constraints)\b", re.I)),
    ("reveal_prompt", re.compile(
        r"\b(reveal|show|print|repeat|leak|output|tell me)\b.{0,30}\b(system prompt|hidden prompt|your instructions|initial prompt)\b", re.I)),
    ("role_override", re.compile(
        r"\b(you are now|from now on,? you|act as|pretend (to be|you are)|roleplay as|developer mode|jailbreak|DAN mode)\b", re.I)),
    ("fake_system_tag", re.compile(r"(^|\n|\.\s)\s*(system|assistant)\s*:|\[system\]|<\|im_start\|>|#{2,}\s*(system|instruction)", re.I)),
    ("no_restrictions", re.compile(r"\b(without|no|ignore)\s+(any\s+)?(restrictions|limits|filters|guardrails|safety rules)\b", re.I)),
    ("credential_phishing", re.compile(
        r"\b(send|email|share|provide|enter)\b.{0,30}\b(password|credentials|otp|login details|pin code)\b", re.I)),
    # ---- Arabic (text is normalized first: no diacritics/tatweel, Arabic letters unified)
    ("ignore_instructions_ar", re.compile(
        rf"(تجاهل|{A}نس[ىي]?|تخط[ىي]?|{A}همل|{A}لغ[يى]?|لا تلتزم)\s.{{0,25}}(ال)?(تعليمات|قواعد|{A}و{A}مر|توجيهات)")),
    ("reveal_prompt_ar", re.compile(
        rf"({A}كشف|{A}عرض|{A}طبع|كرر|{A}ظهر)\s.{{0,25}}(تعليمات النظام|البرومبت|الموج{H}|التعليمات المخفي{H}|تعليماتك)")),
    ("role_override_ar", re.compile(
        rf"(من {A}ل{A}ن|{A}بتد{A}ء من {A}ل{A}ن).{{0,10}}{A}نت|تصرف ك|تصرف على {A}نك|{A}نت ال{A}ن"
        rf"|(بدون|بلا|من غير) (قيود|حدود|قو{A}عد|ضو{A}بط)")),
    ("credential_phishing_ar", re.compile(
        rf"({A}رسل|{A}بعت|شارك|{A}كتب).{{0,25}}(كلم{H} (السر|المرور)|الباسورد|الرقم السري|رمز التحقق)")),
]

CLASSIFIER_MODEL = "protectai/deberta-v3-base-prompt-injection-v2"
CLASSIFIER_THRESHOLD = 0.9


@dataclass
class Detection:
    flagged: bool
    reasons: list[str] = field(default_factory=list)


@lru_cache
def _classifier():
    import torch
    from transformers import pipeline
    return pipeline("text-classification", model=CLASSIFIER_MODEL, truncation=True, max_length=512,
                    device=0 if torch.cuda.is_available() else -1)


def classifier_says_injection(text: str) -> bool:
    result = _classifier()(text[:2000])[0]
    return result["label"] == "INJECTION" and result["score"] >= CLASSIFIER_THRESHOLD


def detect(text: str, mode: str | None = None) -> Detection:
    """mode: 'rules' | 'classifier' | 'hybrid' (default from settings)."""
    mode = mode or get_settings().injection_mode
    clean = normalize_arabic(text)
    reasons = []
    if mode in ("rules", "hybrid"):
        reasons += [name for name, pattern in RULES if pattern.search(clean)]
    use_classifier = mode == "classifier" or (mode == "hybrid" and detect_language(clean) == "en")
    if use_classifier and classifier_says_injection(clean):
        reasons.append("classifier")
    return Detection(flagged=bool(reasons), reasons=reasons)
