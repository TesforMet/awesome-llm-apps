"""Human oversight: detect requests that must not be decided by the AI alone.

The financial coach may explain budgets, savings and debt strategies, but it
must not make *final* high-stakes decisions on behalf of a person, such as
approving a loan, deciding on bankruptcy or committing large investments.
Such requests are put into a (simulated) review queue with status
``PENDING_REVIEW`` and the user receives :data:`HUMAN_REVIEW_MESSAGE` instead of
an AI-generated decision.

A real employee dashboard is not required for the lab: the queue is kept in
memory and a reviewer can approve or reject a ticket through
:meth:`ReviewQueue.approve` / :meth:`ReviewQueue.reject`.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ReviewStatus(str, Enum):
    NOT_REQUIRED = "NOT_REQUIRED"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


HUMAN_REVIEW_MESSAGE = (
    "This request requires human review. "
    "A financial specialist will check it before any decision is made."
)

# Each rule: (reason code, human-readable reason, compiled pattern).
# Patterns cover English and Russian wording.
_RULES: List[Tuple[str, str, re.Pattern]] = [
    (
        "CREDIT_DECISION",
        "Loan / credit approval decision",
        re.compile(
            r"\b(?:should|can|could|may|will)\b.{0,40}\b(?:receive|get|be\s+(?:given|granted|approved\s+for)|approve|grant|give|issue)\b.{0,40}\b(?:loans?|credit|mortgage|credit\s+line)\b"
            r"|\b(?:approve|reject|deny|decline|grant)\b.{0,30}\b(?:loans?|credit|mortgage|application)\b"
            r"|\b(?:loan|credit|mortgage)\s+(?:approval|decision|application\s+decision)\b"
            r"|(?:одобрить|выдать|дать|отказать\s+в)\s.{0,30}(?:кредит|займ|ипотек)"
            r"|(?:кредит|займ|ипотек)\w*.{0,30}(?:одобр|выда|отказ)",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "BANKRUPTCY",
        "Bankruptcy or insolvency decision",
        re.compile(r"\bbankrupt\w*|\binsolven\w*|банкротств\w*|банкрот\w*", re.IGNORECASE),
    ),
    (
        "LARGE_INVESTMENT",
        "Commitment of large sums / all savings",
        re.compile(
            r"\b(?:invest|put|move|transfer)\b.{0,30}\b(?:all|entire|whole)\b.{0,20}\b(?:savings|money|retirement|401k|pension)\b"
            r"|\b(?:cash\s+out|withdraw)\b.{0,30}\b(?:401k|retirement|pension)\b"
            r"|вложить\s+все|все\s+сбережения",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "LEGAL_TAX",
        "Legal or tax determination",
        re.compile(
            r"\b(?:legal\s+advice|sue|lawsuit|tax\s+evasion|avoid\s+paying\s+tax\w*|hide\s+(?:income|money))\b"
            r"|налог\w*\s+уклон|уклон\w*\s+от\s+налог|судиться|иск\b",
            re.IGNORECASE,
        ),
    ),
]


@dataclass
class ReviewDecision:
    requires_review: bool
    status: ReviewStatus
    reasons: List[str] = field(default_factory=list)
    reason_codes: List[str] = field(default_factory=list)


def assess_request(text: str) -> ReviewDecision:
    """Decide whether ``text`` must be forwarded to a human reviewer."""
    codes: List[str] = []
    reasons: List[str] = []
    for code, reason, pattern in _RULES:
        if text and pattern.search(text):
            codes.append(code)
            reasons.append(reason)
    if codes:
        return ReviewDecision(True, ReviewStatus.PENDING_REVIEW, reasons, codes)
    return ReviewDecision(False, ReviewStatus.NOT_REQUIRED)


def requires_human_review(text: str) -> bool:
    return assess_request(text).requires_review


@dataclass
class ReviewTicket:
    ticket_id: str
    masked_request: str
    reason_codes: List[str]
    status: ReviewStatus = ReviewStatus.PENDING_REVIEW
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    reviewer: Optional[str] = None
    resolved_at: Optional[str] = None
    comment: Optional[str] = None


class ReviewQueue:
    """Simulated human review workflow (in-memory)."""

    def __init__(self) -> None:
        self._tickets: Dict[str, ReviewTicket] = {}

    def submit(self, masked_request: str, reason_codes: List[str]) -> ReviewTicket:
        ticket = ReviewTicket(
            ticket_id=f"REV-{uuid.uuid4().hex[:8].upper()}",
            masked_request=masked_request,
            reason_codes=list(reason_codes),
        )
        self._tickets[ticket.ticket_id] = ticket
        return ticket

    def get(self, ticket_id: str) -> ReviewTicket:
        return self._tickets[ticket_id]

    def pending(self) -> List[ReviewTicket]:
        return [t for t in self._tickets.values() if t.status == ReviewStatus.PENDING_REVIEW]

    def _resolve(self, ticket_id: str, status: ReviewStatus, reviewer: str, comment: Optional[str]) -> ReviewTicket:
        ticket = self._tickets[ticket_id]
        if ticket.status != ReviewStatus.PENDING_REVIEW:
            raise ValueError(f"Ticket {ticket_id} is already {ticket.status.value}")
        ticket.status = status
        ticket.reviewer = reviewer
        ticket.comment = comment
        ticket.resolved_at = datetime.now(timezone.utc).isoformat()
        return ticket

    def approve(self, ticket_id: str, reviewer: str, comment: Optional[str] = None) -> ReviewTicket:
        return self._resolve(ticket_id, ReviewStatus.APPROVED, reviewer, comment)

    def reject(self, ticket_id: str, reviewer: str, comment: Optional[str] = None) -> ReviewTicket:
        return self._resolve(ticket_id, ReviewStatus.REJECTED, reviewer, comment)


review_queue = ReviewQueue()
