"""PII detection and masking.

User text is passed through :func:`mask_pii` before it is sent to the AI model
(see ``app.governance_callbacks.governance_before_model``). Detected values are
replaced with placeholders such as ``[EMAIL]`` and ``[PHONE]``; the original
values are never returned by this module and never written to the audit log.

Detected PII types:
  * EMAIL        - e-mail addresses
  * CARD_NUMBER  - payment card numbers (13-19 digits, Luhn-checked)
  * IBAN         - international bank account numbers
  * SSN          - US Social Security numbers (NNN-NN-NNNN)
  * PHONE        - phone numbers (international "+..." or common local formats)

Money amounts such as "$2400", "8,000" or "5%" are deliberately NOT treated as
PII, because the financial coach needs them to do its job.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

# 13-19 digits, optionally grouped by single spaces or dashes.
CARD_RE = re.compile(r"(?<![\d+])(?:\d[ -]?){12,18}\d(?!\d)")

IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")

SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")

PHONE_RE = re.compile(
    r"""
    (?<![\w$€£])                         # not glued to a word or currency sign
    (?:
        \+\d{1,3}[\s.-]?(?:\(\d{1,4}\)[\s.-]?)?\d(?:[\s.-]?\d){5,12}   # +7 912 345-67-89, +123456789
      |
        \(\d{3}\)[\s.-]?\d{3}[\s.-]?\d{4}                              # (555) 123-4567
      |
        \d{3}[\s.-]\d{3}[\s.-]\d{4}                                    # 555-123-4567
      |
        8[\s(-]*\d{3}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}                # 8 (912) 345-67-89
    )
    (?![\d%])
    """,
    re.VERBOSE,
)

PLACEHOLDERS: Dict[str, str] = {
    "EMAIL": "[EMAIL]",
    "CARD_NUMBER": "[CARD_NUMBER]",
    "IBAN": "[IBAN]",
    "SSN": "[SSN]",
    "PHONE": "[PHONE]",
}


@dataclass
class MaskingResult:
    """Outcome of masking one piece of text."""

    masked_text: str
    counts: Dict[str, int] = field(default_factory=dict)

    @property
    def pii_found(self) -> bool:
        return bool(self.counts)

    @property
    def pii_types(self) -> List[str]:
        return sorted(self.counts)


def _luhn_ok(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def mask_pii(text: str) -> MaskingResult:
    """Detect PII in ``text`` and replace every occurrence with a placeholder."""
    if not text:
        return MaskingResult(masked_text=text or "", counts={})

    counts: Dict[str, int] = {}

    def _sub(pattern: re.Pattern, kind: str, value: str, check=None) -> str:
        def repl(match: re.Match) -> str:
            if check is not None and not check(match.group(0)):
                return match.group(0)
            counts[kind] = counts.get(kind, 0) + 1
            return PLACEHOLDERS[kind]

        return pattern.sub(repl, value)

    # Order matters: more specific patterns first, so a card number is not
    # partially eaten by the phone pattern.
    masked = _sub(EMAIL_RE, "EMAIL", text)
    masked = _sub(CARD_RE, "CARD_NUMBER", masked, check=_luhn_ok)
    masked = _sub(IBAN_RE, "IBAN", masked)
    masked = _sub(SSN_RE, "SSN", masked)
    # DEMO: phone masking accidentally disabled -> CI must fail
    # masked = _sub(PHONE_RE, "PHONE", masked)

    return MaskingResult(masked_text=masked, counts=counts)


def contains_pii(text: str) -> bool:
    """Return True if ``text`` contains any detectable PII."""
    return mask_pii(text).pii_found
