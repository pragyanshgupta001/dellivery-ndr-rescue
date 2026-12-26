import re

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any


ACTION_MAPPING = {
    "reattempt": "REATTEMPT",
    "address_update": "UPDATE_ADDRESS",
    "prepaid": "SWITCH_TO_PREPAID",
    "rto": "CONFIRM_RTO",
    "opt_out": "OPT_OUT",
}

RECOVERY_ACTIONS = {
    "reattempt",
    "address_update",
    "prepaid",
}


@dataclass
class EvaluationResult:
    conversation_id: str
    language: str
    reason_code: str
    expected_action: str

    actual_action: str | None = None

    status: str = "FAIL"
    category: str = "structured"

    failures: list[str] = field(
        default_factory=list
    )

    latency_ms: float = 0

    classification_sources: dict = field(
        default_factory=dict
    )


def as_value(value: Any) -> str:

    if value is None:
        return ""

    return str(
        getattr(value, "value", value)
    )


def normalize(value: Any) -> str:

    text = str(value or "").casefold()

    text = re.sub(
        r"[\W_]+",
        " ",
        text
    )

    return " ".join(text.split())


def score_payload(
    gold: dict,
    action_type: str,
    payload: dict,
    reference_date: date
) -> list[str]:

    failures = []

    expected = gold["action"]

    expected_action = ACTION_MAPPING.get(
        expected
    )

    if action_type != expected_action:
        return ["wrong_action"]

    if expected == "reattempt":

        expected_date = (
            reference_date
            + timedelta(
                days=gold["day_offset"]
            )
        ).isoformat()

        if str(payload.get("date")) != expected_date:
            failures.append("wrong_delivery_date")

        if payload.get("slot") != gold["slot"]:
            failures.append("wrong_delivery_slot")

    elif expected == "address_update":

        for field_name in [
            "line1",
            "landmark",
            "pincode",
        ]:

            actual = normalize(
                payload.get(field_name)
            )

            expected_value = normalize(
                gold.get(field_name)
            )

            if actual != expected_value:

                failures.append(
                    f"wrong_{field_name}"
                )

        rejected_pin = gold.get(
            "must_reject_pincode"
        )

        if rejected_pin and str(
            payload.get("pincode")
        ) == str(rejected_pin):

            failures.append(
                "invalid_pincode_accepted"
            )

    elif expected == "prepaid":

        if normalize(
            payload.get("mode")
        ) != "prepaid":

            failures.append(
                "wrong_payment_mode"
            )

    return failures