import hashlib
import json

from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.schemas.actions import (
    ACTION_SCHEMAS,
    ActionType
)


IST = ZoneInfo("Asia/Kolkata")


class ActionValidationError(ValueError):
    pass


class ActionConflictError(ValueError):
    pass


def validate_payload(
    action_type: ActionType,
    payload: dict
) -> dict:

    action_type = ActionType(action_type)

    schema = ACTION_SCHEMAS[action_type]

    validated = schema.model_validate(payload)

    return validated.model_dump(
        mode="json",
        by_alias=True,
        exclude_none=True
    )


def validate_delivery_date(
    delivery_date: str,
    today: date | None = None
) -> None:

    today = today or datetime.now(IST).date()

    requested_date = date.fromisoformat(delivery_date)

    if requested_date < today:
        raise ActionValidationError(
            "Delivery date cannot be in the past"
        )

    if requested_date > today + timedelta(days=3):
        raise ActionValidationError(
            "Delivery date must be within three days"
        )

    if requested_date.weekday() == 6:
        raise ActionValidationError(
            "Delivery is unavailable on Sunday"
        )


def generate_payload_hash(payload: dict) -> str:

    canonical_payload = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )

    return hashlib.sha256(
        canonical_payload.encode("utf-8")
    ).hexdigest()


def generate_idempotency_key(
    conversation_id: UUID,
    proposal_version: int
) -> str:

    raw_key = (
        f"ndr-rescue:"
        f"{conversation_id}:"
        f"{proposal_version}"
    )

    return hashlib.sha256(
        raw_key.encode("utf-8")
    ).hexdigest()