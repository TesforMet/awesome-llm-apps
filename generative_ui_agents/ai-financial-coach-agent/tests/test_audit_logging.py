"""Unit tests for Audit Logging (app/audit_logger.py)."""

from datetime import datetime

import pytest

from app.audit_logger import AuditLogger, EventType, fingerprint

REQUIRED_EVENTS = [
    EventType.REQUEST_RECEIVED,
    EventType.PII_MASKED,
    EventType.HUMAN_REVIEW_REQUESTED,
    EventType.AI_RESPONSE_GENERATED,
    EventType.GOVERNANCE_CONTROL_TRIGGERED,
]


@pytest.fixture
def logger(tmp_path):
    return AuditLogger(tmp_path / "audit.log")


@pytest.mark.parametrize("event", REQUIRED_EVENTS)
def test_each_required_event_is_recorded(logger, event):
    logger.log_event(event, session_id="s1", agent="FinanceCoachAgent")
    events = logger.read_events(event)
    assert len(events) == 1
    assert events[0]["event_type"] == event.value


def test_record_has_timestamp_and_event_type(logger):
    record = logger.log_event(EventType.REQUEST_RECEIVED, session_id="s1")
    assert set(record) >= {"timestamp", "event_type", "details"}
    datetime.fromisoformat(record["timestamp"])  # valid ISO-8601
    assert record["timestamp"].endswith("+00:00")  # UTC


def test_log_is_written_to_file_as_json_lines(logger):
    for e in REQUIRED_EVENTS:
        logger.log_event(e)
    lines = logger.path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == len(REQUIRED_EVENTS)
    assert [ev["event_type"] for ev in logger.read_events()] == [e.value for e in REQUIRED_EVENTS]


def test_secrets_are_not_stored(logger):
    logger.log_event(
        EventType.GOVERNANCE_CONTROL_TRIGGERED,
        password="hunter2",
        api_key="AIzaSyD-very-secret-key-1234567890",
        token="abc",
        headers={"Authorization": "Bearer xyz"},
        note="key AIzaSyD-very-secret-key-1234567890 leaked",
    )
    raw = logger.path.read_text(encoding="utf-8")
    assert "hunter2" not in raw
    assert "AIzaSyD-very-secret-key-1234567890" not in raw
    assert "Bearer xyz" not in raw
    details = logger.read_events()[0]["details"]
    assert details["password"] == "[REDACTED]"
    assert details["api_key"] == "[REDACTED]"
    assert details["headers"]["Authorization"] == "[REDACTED]"


def test_personal_data_is_masked_in_log(logger):
    logger.log_event(EventType.PII_MASKED, note="user john@example.com, +123456789")
    raw = logger.path.read_text(encoding="utf-8")
    assert "john@example.com" not in raw
    assert "+123456789" not in raw
    assert "[EMAIL]" in raw and "[PHONE]" in raw


def test_session_id_is_pseudonymised(logger):
    record = logger.log_event(EventType.REQUEST_RECEIVED, session_id="real-session-123")
    assert record["session"] == fingerprint("real-session-123")
    assert "real-session-123" not in logger.path.read_text(encoding="utf-8")


def test_unknown_event_type_rejected(logger):
    with pytest.raises(ValueError):
        logger.log_event("SOMETHING_ELSE")
