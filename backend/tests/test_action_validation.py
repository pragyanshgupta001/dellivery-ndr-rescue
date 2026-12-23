from datetime import date
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.schemas.actions import ActionType

from app.services.action_utils import (
    ActionValidationError,
    validate_payload,
    validate_delivery_date,
    generate_idempotency_key,
    generate_payload_hash
)


def test_valid_reattempt_payload():

    result = validate_payload(
        ActionType.REATTEMPT,
        {
            "date": "2026-12-24",
            "slot": "morning"
        }
    )

    assert result["slot"] == "morning"


def test_invalid_delivery_slot():

    with pytest.raises(ValidationError):

        validate_payload(
            ActionType.REATTEMPT,
            {
                "date": "2026-12-24",
                "slot": "midnight"
            }
        )


def test_invalid_pincode():

    with pytest.raises(ValidationError):

        validate_payload(
            ActionType.UPDATE_ADDRESS,
            {
                "line1": "House 14",
                "city": "Delhi",
                "pincode": "12345"
            }
        )


def test_past_delivery_date():

    with pytest.raises(ActionValidationError):

        validate_delivery_date(
            "2026-12-22",
            today=date(2026, 12, 23)
        )


def test_date_outside_allowed_window():

    with pytest.raises(ActionValidationError):

        validate_delivery_date(
            "2026-12-30",
            today=date(2026, 12, 23)
        )


def test_sunday_delivery():

    with pytest.raises(ActionValidationError):

        validate_delivery_date(
            "2026-12-27",
            today=date(2026, 12, 25)
        )


def test_same_proposal_generates_same_key():

    conversation_id = uuid4()

    key1 = generate_idempotency_key(
        conversation_id, 1
    )

    key2 = generate_idempotency_key(
        conversation_id, 1
    )

    assert key1 == key2


def test_different_proposal_generates_different_key():

    conversation_id = uuid4()

    key1 = generate_idempotency_key(
        conversation_id, 1
    )

    key2 = generate_idempotency_key(
        conversation_id, 2
    )

    assert key1 != key2


def test_payload_hash_ignores_key_order():

    first = {
        "date": "2026-12-24",
        "slot": "morning"
    }

    second = {
        "slot": "morning",
        "date": "2026-12-24"
    }

    assert (
        generate_payload_hash(first)
        == generate_payload_hash(second)
    )


def test_modified_payload_has_different_hash():

    first = {"slot": "morning"}

    second = {"slot": "evening"}

    assert (
        generate_payload_hash(first)
        != generate_payload_hash(second)
    )