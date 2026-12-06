"""Console demo of the governance controls (no Gemini key required).

    python governance_demo.py
"""

import os
import tempfile

os.environ.setdefault("AUDIT_LOG_PATH", os.path.join(tempfile.mkdtemp(), "audit.log"))

from app.audit_logger import EventType, audit_logger, fingerprint  # noqa: E402
from app.human_review import HUMAN_REVIEW_MESSAGE, assess_request, review_queue  # noqa: E402
from app.privacy import mask_pii  # noqa: E402

print("=== 1. PII protection ===")
original = "My name is John. Contact me at john@example.com or +123456789."
result = mask_pii(original)
print("Original input :", original)
print("Sent to model  :", result.masked_text)
print("Detected       :", result.counts)
audit_logger.log_event(EventType.REQUEST_RECEIVED, session_id="demo", message_fingerprint=fingerprint(result.masked_text))
audit_logger.log_event(EventType.PII_MASKED, session_id="demo", pii_types=result.pii_types, pii_count=sum(result.counts.values()))

print("\n=== 2. Human oversight ===")
request = "Should this customer receive a loan?"
decision = assess_request(request)
print("User request   :", request)
print("Requires review:", decision.requires_review, "| status:", decision.status.value, "| reasons:", decision.reason_codes)
ticket = review_queue.submit(request, decision.reason_codes)
print("Reply to user  :", HUMAN_REVIEW_MESSAGE, f"Ticket: {ticket.ticket_id}")
audit_logger.log_event(EventType.HUMAN_REVIEW_REQUESTED, session_id="demo", ticket_id=ticket.ticket_id, status=ticket.status)
audit_logger.log_event(EventType.GOVERNANCE_CONTROL_TRIGGERED, session_id="demo", control="HUMAN_OVERSIGHT", ticket_id=ticket.ticket_id)
print("Pending tickets:", [t.ticket_id for t in review_queue.pending()])
review_queue.approve(ticket.ticket_id, reviewer="credit-analyst-1", comment="Checked income documents")
print("After review   :", ticket.ticket_id, "->", review_queue.get(ticket.ticket_id).status.value, "by", ticket.reviewer)

print("\n=== 3. Regular request goes to the AI ===")
regular = "Analyze my budget"
print("User request   :", regular, "| requires review:", assess_request(regular).requires_review)
audit_logger.log_event(EventType.AI_RESPONSE_GENERATED, session_id="demo", agent="BudgetAnalysisAgent", response_length=834,
                       api_key="AIzaSy-this-secret-must-not-be-logged")

print(f"\n=== 4. Audit log ({audit_logger.path}) ===")
with open(audit_logger.path, encoding="utf-8") as fh:
    print(fh.read().rstrip())
