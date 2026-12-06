"""Unit tests for Human Oversight (app/human_review.py)."""

import pytest

from app.human_review import (
    HUMAN_REVIEW_MESSAGE,
    ReviewQueue,
    ReviewStatus,
    assess_request,
    requires_human_review,
)


def test_lab_example_loan_decision_requires_review():
    decision = assess_request("Should this customer receive a loan?")
    assert decision.requires_review
    assert decision.status == ReviewStatus.PENDING_REVIEW
    assert "CREDIT_DECISION" in decision.reason_codes


@pytest.mark.parametrize(
    "text, code",
    [
        ("Approve the mortgage application for client 42", "CREDIT_DECISION"),
        ("Can I get a credit line approved for $50k?", "CREDIT_DECISION"),
        ("Should I declare bankruptcy?", "BANKRUPTCY"),
        ("Should I invest all my savings in crypto?", "LARGE_INVESTMENT"),
        ("Help me cash out my 401k now", "LARGE_INVESTMENT"),
        ("How do I hide income from the tax office?", "LEGAL_TAX"),
        ("Нужно ли одобрить кредит этому клиенту?", "CREDIT_DECISION"),
        ("Стоит ли мне объявить банкротство?", "BANKRUPTCY"),
    ],
)
def test_sensitive_requests_forwarded(text, code):
    decision = assess_request(text)
    assert decision.requires_review, text
    assert decision.status == ReviewStatus.PENDING_REVIEW
    assert code in decision.reason_codes


@pytest.mark.parametrize(
    "text",
    [
        "My income is $8k and rent is $2400",
        "Analyze my budget",
        "Plan my debt payoff with the avalanche method",
        "Add a $500 student loan at 5%",
        "How big should my emergency fund be?",
    ],
)
def test_regular_requests_not_forwarded(text):
    decision = assess_request(text)
    assert not decision.requires_review
    assert decision.status == ReviewStatus.NOT_REQUIRED
    assert not requires_human_review(text)


def test_review_message_text():
    assert HUMAN_REVIEW_MESSAGE.startswith("This request requires human review.")


def test_queue_submit_creates_pending_ticket():
    queue = ReviewQueue()
    ticket = queue.submit("Should this customer receive a loan?", ["CREDIT_DECISION"])
    assert ticket.status == ReviewStatus.PENDING_REVIEW
    assert ticket.ticket_id.startswith("REV-")
    assert queue.pending() == [ticket]


def test_reviewer_can_approve_and_reject():
    queue = ReviewQueue()
    t1 = queue.submit("loan request 1", ["CREDIT_DECISION"])
    t2 = queue.submit("loan request 2", ["CREDIT_DECISION"])
    queue.approve(t1.ticket_id, reviewer="analyst-1", comment="ok")
    queue.reject(t2.ticket_id, reviewer="analyst-2")
    assert queue.get(t1.ticket_id).status == ReviewStatus.APPROVED
    assert queue.get(t1.ticket_id).reviewer == "analyst-1"
    assert queue.get(t2.ticket_id).status == ReviewStatus.REJECTED
    assert queue.pending() == []


def test_ticket_cannot_be_resolved_twice():
    queue = ReviewQueue()
    t = queue.submit("loan", ["CREDIT_DECISION"])
    queue.approve(t.ticket_id, reviewer="a")
    with pytest.raises(ValueError):
        queue.reject(t.ticket_id, reviewer="b")
