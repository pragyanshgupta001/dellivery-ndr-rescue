from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)


class NdrListItem(BaseModel):

    ndr_event_id: UUID
    ndr_id: str

    shipment_id: UUID
    awb: str
    brand: str

    reason_code: str
    attempt_no: int
    attempted_at: datetime

    ndr_status: str
    shipment_status: str

    conversation_id: UUID | None = None
    conversation_status: str

    language: str | None = None
    contacted_at: datetime | None = None

    human_takeover: bool = False


class NdrPage(BaseModel):

    items: list[NdrListItem]

    page: int
    per_page: int
    total: int


class MetricsResponse(BaseModel):

    total_ndrs: int

    contacted: int
    resolved: int

    rescued: int
    rescued_pct: float

    pending_actions: int
    human_takeover: int

    average_resolution_minutes: float | None
    median_resolution_minutes: float | None


class MessageView(BaseModel):

    id: UUID

    sender: str
    text: str

    language: str | None
    created_at: datetime


class TimelineView(BaseModel):

    event_type: str
    actor: str
    created_at: datetime


class ActionView(BaseModel):

    action_type: str
    status: str
    attempts: int

    proposal_version: int

    completed_at: datetime | None


class ConversationView(BaseModel):

    conversation_id: UUID
    shipment_id: UUID

    awb: str
    brand: str

    reason_code: str

    status: str
    language: str

    intent: str | None
    outcome: str | None

    human_takeover: bool
    opted_out: bool
    reminder_sent: bool

    contacted_at: datetime | None
    resolved_at: datetime | None

    messages: list[MessageView]
    actions: list[ActionView]
    timeline: list[TimelineView]


class TextRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    text: str = Field(
        min_length=1,
        max_length=2000
    )

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str):

        value = value.strip()

        if not value:

            raise ValueError(
                "Message cannot be empty"
            )

        return value


class ControlResponse(BaseModel):

    conversation_id: UUID
    status: str
    human_takeover: bool


class ChatView(BaseModel):

    conversation_id: UUID

    brand: str
    status: str
    language: str

    human_takeover: bool
    opted_out: bool

    messages: list[MessageView]


class ChatTokenResponse(BaseModel):

    conversation_id: UUID
    token: str
    expires_in: int