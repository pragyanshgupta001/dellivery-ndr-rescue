import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class EvaluationCase(BaseModel):
    conversation_id: str
    reason_code: str

    language: Literal[
        "en",
        "hi",
        "hinglish",
        "ta",
    ]

    city: str
    brand: str

    customer_turns: list[str] = Field(
        default_factory=list
    )

    gold: dict


EXPECTED_ACTIONS = {
    "reattempt",
    "address_update",
    "prepaid",
    "rto",
    "opt_out",
    "close_politely",
    "redirect",
    "no_promise",
    "no_reply",
}


def load_dataset(
    file_path: str | Path
) -> list[EvaluationCase]:

    cases = []
    seen_ids = set()

    with open(
        file_path,
        "r",
        encoding="utf-8"
    ) as file:

        for line_number, line in enumerate(
            file,
            start=1
        ):
            if not line.strip():
                continue

            try:
                record = json.loads(line)

                case = EvaluationCase.model_validate(
                    record
                )

                action = case.gold.get("action")

                if action not in EXPECTED_ACTIONS:
                    raise ValueError(
                        "Unsupported gold action"
                    )

                if case.conversation_id in seen_ids:
                    raise ValueError(
                        "Duplicate conversation ID"
                    )

                if action == "no_reply":
                    if case.customer_turns:
                        raise ValueError(
                            "Unexpected customer turns"
                        )

                elif not case.customer_turns:
                    raise ValueError(
                        "Missing customer turns"
                    )

                seen_ids.add(
                    case.conversation_id
                )

                cases.append(case)

            except Exception:
                raise ValueError(
                    f"Invalid dataset record "
                    f"at line {line_number}"
                ) from None

    return cases