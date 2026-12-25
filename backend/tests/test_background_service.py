import pytest

from app.services.background_service import (
    followup_allowed,
    reminder_text,
    recovery_delay
)


@pytest.mark.parametrize(
    "status,opted_out,takeover,replied,expected",
    [
        ("ACTIVE", False, False, False, True),
        ("ACTIVE", True, False, False, False),
        ("ACTIVE", False, True, False, False),
        ("ACTIVE", False, False, True, False),
        ("RESOLVED", False, False, False, False)
    ]
)
def test_followup_policy(
    status,
    opted_out,
    takeover,
    replied,
    expected
):

    assert followup_allowed(
        status=status,
        opted_out=opted_out,
        human_takeover=takeover,
        has_customer_reply=replied
    ) == expected


def test_reminder_languages():

    messages = [
        reminder_text(language)
        for language in [
            "en",
            "hi",
            "hinglish",
            "ta"
        ]
    ]

    assert len(set(messages)) == 4

    assert all(
        isinstance(message, str)
        and message.strip()
        for message in messages
    )


def test_unknown_language_fallback():

    assert reminder_text("unknown") == (
        reminder_text("en")
    )


def test_recovery_backoff():

    assert recovery_delay(1) == 60

    assert recovery_delay(2) == 120

    assert recovery_delay(3) == 240

    assert recovery_delay(10) == 900