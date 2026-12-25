from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator
)


class StartConversationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    awb: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$"
    )

    tms_api_key: SecretStr = Field(
        min_length=1,
        max_length=512
    )


class CustomerMessageRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    text: str = Field(
        min_length=1,
        max_length=2000
    )

    @field_validator("text")
    @classmethod
    def validate_message(cls, value: str):

        value = value.strip()

        if not value:
            raise ValueError(
                "Message cannot be empty"
            )

        return value


class AgentMessageResponse(BaseModel):

    text: str


class StartConversationResponse(BaseModel):

    conversation_id: UUID

    messages: list[AgentMessageResponse]


class CustomerMessageResponse(BaseModel):

    messages: list[AgentMessageResponse]