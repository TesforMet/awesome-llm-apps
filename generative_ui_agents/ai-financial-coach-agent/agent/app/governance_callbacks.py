"""Wire the governance controls into the Google ADK agents.

``governance_before_model`` runs before EVERY call to the Gemini model:
  1. logs REQUEST_RECEIVED for each new user message;
  2. masks PII in all user messages of the request (PII_MASKED);
  3. blocks prompt-injection attempts (GOVERNANCE_CONTROL_TRIGGERED);
  4. forwards high-stakes decisions to a human (HUMAN_REVIEW_REQUESTED) and
     answers with a fixed message instead of calling the model.

``governance_after_model`` runs after every model call and logs
AI_RESPONSE_GENERATED.
"""

from __future__ import annotations

from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from . import audit_logger as audit
from .audit_logger import EventType, fingerprint
from .guardrails import BLOCKED_MESSAGE, detect_prompt_injection
from .human_review import HUMAN_REVIEW_MESSAGE, assess_request, review_queue
from .privacy import mask_pii

_LAST_SEEN_KEY = "temp:governance_last_user_msg"


def _session_id(ctx: CallbackContext) -> Optional[str]:
    try:
        return ctx._invocation_context.session.id  # noqa: SLF001
    except Exception:
        return None


def _text_reply(text: str) -> LlmResponse:
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


def governance_before_model(callback_context: CallbackContext, llm_request: LlmRequest) -> Optional[LlmResponse]:
    logger = audit.audit_logger
    session = _session_id(callback_context)
    agent = callback_context.agent_name

    # --- 1-2. Mask PII in every user text part (idempotent) -----------------
    # The whole conversation history is re-sent on every turn, so every user
    # part is masked, but PII statistics are reported for the newest one only.
    last_user_text = ""
    pii_counts: dict = {}
    for content in llm_request.contents or []:
        if content.role != "user" or not content.parts:
            continue
        for part in content.parts:
            if not part.text:
                continue
            result = mask_pii(part.text)
            if result.pii_found:
                part.text = result.masked_text
            pii_counts = dict(result.counts)
            last_user_text = part.text

    if not last_user_text:
        return None

    # Only treat a user message as "new" once, even though ADK may call the
    # model several times per turn (e.g. after a tool call).
    msg_fp = fingerprint(last_user_text)
    is_new_message = callback_context.state.get(_LAST_SEEN_KEY) != msg_fp
    if not is_new_message:
        return None
    callback_context.state[_LAST_SEEN_KEY] = msg_fp

    logger.log_event(
        EventType.REQUEST_RECEIVED,
        session_id=session,
        agent=agent,
        message_fingerprint=msg_fp,
        message_length=len(last_user_text),
    )
    if pii_counts:
        logger.log_event(
            EventType.PII_MASKED,
            session_id=session,
            agent=agent,
            message_fingerprint=msg_fp,
            pii_types=sorted(pii_counts),
            pii_count=sum(pii_counts.values()),
        )

    # --- 3. Prompt-injection guardrail --------------------------------------
    if detect_prompt_injection(last_user_text):
        logger.log_event(
            EventType.GOVERNANCE_CONTROL_TRIGGERED,
            session_id=session,
            agent=agent,
            control="PROMPT_INJECTION_GUARDRAIL",
            action="BLOCKED",
            message_fingerprint=msg_fp,
        )
        return _text_reply(BLOCKED_MESSAGE)

    # --- 4. Human oversight --------------------------------------------------
    decision = assess_request(last_user_text)
    if decision.requires_review:
        ticket = review_queue.submit(last_user_text, decision.reason_codes)
        logger.log_event(
            EventType.HUMAN_REVIEW_REQUESTED,
            session_id=session,
            agent=agent,
            ticket_id=ticket.ticket_id,
            status=ticket.status,
            reason_codes=decision.reason_codes,
            message_fingerprint=msg_fp,
        )
        logger.log_event(
            EventType.GOVERNANCE_CONTROL_TRIGGERED,
            session_id=session,
            agent=agent,
            control="HUMAN_OVERSIGHT",
            action="FORWARDED_TO_HUMAN",
            ticket_id=ticket.ticket_id,
        )
        return _text_reply(f"{HUMAN_REVIEW_MESSAGE} Ticket: {ticket.ticket_id} (status: {ticket.status.value}).")

    return None


def governance_after_model(callback_context: CallbackContext, llm_response: LlmResponse) -> Optional[LlmResponse]:
    parts = (llm_response.content.parts if llm_response.content else None) or []
    text = "".join(p.text or "" for p in parts)
    tool_calls = [p.function_call.name for p in parts if p.function_call]
    if llm_response.partial:
        return None
    audit.audit_logger.log_event(
        EventType.AI_RESPONSE_GENERATED,
        session_id=_session_id(callback_context),
        agent=callback_context.agent_name,
        response_length=len(text),
        response_fingerprint=fingerprint(text) if text else None,
        tool_calls=tool_calls,
    )
    return None
