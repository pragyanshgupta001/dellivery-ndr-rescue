from dataclasses import dataclass
from typing import Literal

from typing_extensions import TypedDict

from pydantic import BaseModel, ConfigDict


Language = Literal[
    "en",
    "hi",
    "hinglish",
    "ta"
]


ModelIntent = Literal[
    "REATTEMPT",
    "UPDATE_ADDRESS",
    "SWITCH_TO_PREPAID",
    "REFUSAL",
    "CHANGE",
    "OFF_TOPIC",
    "UNKNOWN"
]


Intent = Literal[
    "REATTEMPT",
    "UPDATE_ADDRESS",
    "SWITCH_TO_PREPAID",
    "REFUSAL",
    "CHANGE",
    "CONFIRM",
    "OPT_OUT",
    "ABUSE",
    "REFUND_DISCOUNT",
    "OFF_TOPIC",
    "UNKNOWN"
]


class IntentDecision(BaseModel):

    model_config = ConfigDict(extra="forbid")

    intent: ModelIntent

    language: Language

    delivery_day: Literal[
        "today",
        "tomorrow",
        "day_after_tomorrow",
        "unknown"
    ] = "unknown"

    delivery_slot: Literal[
        "morning",
        "afternoon",
        "evening",
        "unknown"
    ] = "unknown"


@dataclass(frozen=True)
class ClassificationResult:

    decision: IntentDecision

    source: str


class AgentState(TypedDict, total=False):

    language: Language

    reason_code: str

    awaiting_confirmation: bool

    pending_action: str | None

    signals: list[str]

    safe_utterance: str

    safety_intent: Intent | None

    local_intent: Intent | None

    intent: Intent

    classification_source: str

    model_day: str

    model_slot: str