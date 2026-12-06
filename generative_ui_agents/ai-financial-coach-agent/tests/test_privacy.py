"""Unit tests for PII protection (app/privacy.py)."""

import pytest

from app.privacy import contains_pii, mask_pii


def test_lab_example_email_and_phone_are_masked():
    result = mask_pii("My name is John. Contact me at john@example.com or +123456789.")
    assert result.masked_text == "My name is John. Contact me at [EMAIL] or [PHONE]."
    assert result.counts == {"EMAIL": 1, "PHONE": 1}


@pytest.mark.parametrize(
    "email",
    ["john@example.com", "anna.petrova+bank@mail.ru", "first_last@sub.domain.co.uk", "A.B@EXAMPLE.ORG"],
)
def test_emails_detected(email):
    result = mask_pii(f"write to {email} please")
    assert email not in result.masked_text
    assert "[EMAIL]" in result.masked_text
    assert result.pii_types == ["EMAIL"]


@pytest.mark.parametrize(
    "phone",
    [
        "+123456789",
        "+1 (555) 123-4567",
        "+7 912 345-67-89",
        "+44 20 7946 0958",
        "(555) 123-4567",
        "555-123-4567",
        "555.123.4567",
        "8 (912) 345-67-89",
    ],
)
def test_phone_numbers_detected(phone):
    result = mask_pii(f"call me at {phone} tomorrow")
    assert phone not in result.masked_text
    assert result.masked_text == "call me at [PHONE] tomorrow"


@pytest.mark.parametrize(
    "text",
    [
        "My income is $8,000 and rent is $2400",
        "Student loan of 15000 at 5.5% interest",
        "I have 2 dependants and spend 450 on food",
        "Pay 1200 per month for 36 months",
    ],
)
def test_money_amounts_are_not_masked(text):
    result = mask_pii(text)
    assert result.masked_text == text
    assert not result.pii_found


def test_valid_card_number_masked_invalid_kept():
    assert mask_pii("card 4111 1111 1111 1111").masked_text == "card [CARD_NUMBER]"
    # Fails the Luhn check -> not a card number.
    assert "[CARD_NUMBER]" not in mask_pii("ref 1234 5678 9012 3456").masked_text


def test_iban_and_ssn_masked():
    result = mask_pii("IBAN DE89 3704 0044 0532 0130 00, SSN 123-45-6789")
    assert result.masked_text == "IBAN [IBAN], SSN [SSN]"


def test_multiple_pii_counted():
    result = mask_pii("a@b.com, c@d.org, +15551234567")
    assert result.counts == {"EMAIL": 2, "PHONE": 1}


def test_masking_is_idempotent():
    once = mask_pii("john@example.com +123456789").masked_text
    assert mask_pii(once).masked_text == once
    assert not mask_pii(once).pii_found


def test_empty_and_clean_text():
    assert mask_pii("").masked_text == ""
    assert not contains_pii("How can I build an emergency fund?")
    assert contains_pii("my mail is x@y.io")
