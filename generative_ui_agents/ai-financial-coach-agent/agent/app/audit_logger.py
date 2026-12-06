"""Audit logging of AI-related events.

Events are appended as JSON Lines (one JSON object per line) to the file given
by the ``AUDIT_LOG_PATH`` environment variable (default ``logs/audit.log``).
Every record has a UTC ``timestamp`` and an ``event_type``.

What is NOT stored:
  * passwords, API keys, tokens, secrets, authorization headers - keys with such
    names are replaced by ``[REDACTED]``;
  * raw personal data - every string value is passed through ``mask_pii``;
  * the full user prompt / AI answer - only their length and a short hash, so an
    auditor can correlate events without reading private conversations.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from .privacy import mask_pii


class EventType(str, Enum):
    REQUEST_RECEIVED = "REQUEST_RECEIVED"
    PII_MASKED = "PII_MASKED"
    HUMAN_REVIEW_REQUESTED = "HUMAN_REVIEW_REQUESTED"
    AI_RESPONSE_GENERATED = "AI_RESPONSE_GENERATED"
    GOVERNANCE_CONTROL_TRIGGERED = "GOVERNANCE_CONTROL_TRIGGERED"


SENSITIVE_KEY_RE = re.compile(
    r"pass(word|wd)?|secret|token|api[_-]?key|apikey|authorization|auth|credential|cookie|session[_-]?key",
    re.IGNORECASE,
)
SECRET_VALUE_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_\-]{20,}|sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._\-]{10,})"
)
REDACTED = "[REDACTED]"


def fingerprint(text: str) -> str:
    """Short, non-reversible fingerprint used instead of storing raw text."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def _sanitize(value: Any, key: Optional[str] = None) -> Any:
    if key is not None and SENSITIVE_KEY_RE.search(key):
        return REDACTED
    if isinstance(value, dict):
        return {k: _sanitize(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(v) for v in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, str):
        value = SECRET_VALUE_RE.sub(REDACTED, value)
        return mask_pii(value).masked_text
    return value


class AuditLogger:
    def __init__(self, path: Optional[str | os.PathLike] = None) -> None:
        self.path = Path(path or os.getenv("AUDIT_LOG_PATH", "logs/audit.log"))
        self._lock = threading.Lock()

    def log_event(self, event_type: EventType | str, session_id: Optional[str] = None, **details: Any) -> Dict[str, Any]:
        record: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": EventType(event_type).value,
            "session": fingerprint(session_id) if session_id else None,
            "details": _sanitize(details),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False)
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        return record

    def read_events(self, event_type: EventType | str | None = None) -> List[Dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as fh:
            events = [json.loads(line) for line in fh if line.strip()]
        if event_type is not None:
            wanted = EventType(event_type).value
            events = [e for e in events if e["event_type"] == wanted]
        return events


audit_logger = AuditLogger()
