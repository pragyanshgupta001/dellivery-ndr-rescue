from typing import Literal

from pydantic import BaseModel, Field

from app.agent.state import Language

from app.schemas.actions import ActionType


ConversationStage = Literal[
    "COLLECTING",
    "AWAITING_CONFIRMATION",
    "CONFIRMED",
    "OPTED_OUT",
    "CLOSED",
    "HANDOFF"
]


class ActionProposal(BaseModel):

    version: int

    action_type: ActionType

    payload: dict


class ConversationState(BaseModel):

    reason_code: str

    language: Language = "en"

    stage: ConversationStage = "COLLECTING"

    active_action: ActionType | None = None

    payment_mode: str = "COD"

    current_address: dict = Field(
        default_factory=dict
    )

    draft: dict = Field(
        default_factory=dict
    )

    expected_field: str | None = None

    proposal_version: int = 0

    proposal: ActionProposal | None = None

    classification_source: str | None = None

    execution_notice_sent: bool = False

    execution_completed: bool = False


class TurnResult(BaseModel):

    state: ConversationState

    messages: list[str] = Field(
        default_factory=list
    )

    ready_action: ActionProposal | None = None