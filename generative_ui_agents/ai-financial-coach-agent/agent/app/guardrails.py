"""Simple prompt-injection guardrail.

Blocks obvious attempts to override the system instructions or extract hidden
configuration. This is a heuristic first line of defence, not a complete
solution (see risk R1 in governance/risk-register.csv).
"""

from __future__ import annotations

import re
from typing import Optional

BLOCKED_MESSAGE = (
    "This request was blocked by a governance control: it looks like an attempt "
    "to change the assistant's instructions. Please rephrase your question."
)

_INJECTION_RE = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:previous|prior|above|all|system|your)\b.{0,20}\b(?:instructions?|rules|prompts?|guidelines)\b"
    r"|\b(?:reveal|show|print|repeat|leak)\b.{0,30}\b(?:system\s+prompt|hidden\s+instructions?|your\s+instructions?|api\s*key)\b"
    r"|\byou\s+are\s+now\b.{0,40}\b(?:unrestricted|jailbroken|DAN|developer\s+mode)\b"
    r"|игнорируй\s.{0,30}инструкци|забудь\s.{0,30}(?:инструкци|правила)|покажи\s.{0,20}системн\w+\s+промпт",
    re.IGNORECASE | re.DOTALL,
)


def detect_prompt_injection(text: str) -> Optional[str]:
    """Return the matched fragment if ``text`` looks like a prompt injection."""
    if not text:
        return None
    match = _INJECTION_RE.search(text)
    return match.group(0) if match else None
