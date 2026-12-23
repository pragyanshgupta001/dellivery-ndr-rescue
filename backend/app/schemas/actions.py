from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ActionType(str, Enum):
    REATTEMPT = "REATTEMPT"
    UPDATE_ADDRESS = "UPDATE_ADDRESS"
    SWITCH_TO_PREPAID = "SWITCH_TO_PREPAID"
    CONFIRM_RTO = "CONFIRM_RTO"
    OPT_OUT = "OPT_OUT"


class ActionStatus(str, Enum):
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    UNKNOWN = "UNKNOWN"


class BaseActionPayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )


class ReattemptPayload(BaseActionPayload):
    delivery_date: date = Field(alias="date")

    slot: Literal[
        "morning",
        "afternoon",
        "evening"
    ]

    note: str | None = Field(
        default=None,
        max_length=300
    )


class AddressPayload(BaseActionPayload):
    line1: str = Field(min_length=3, max_length=300)

    city: str = Field(min_length=2, max_length=100)

    pincode: str = Field(pattern=r"^[0-9]{6}$")

    landmark: str | None = Field(
        default=None,
        max_length=200
    )


class PaymentPayload(BaseActionPayload):
    mode: Literal["prepaid"] = "prepaid"


class RTOPayload(BaseActionPayload):
    reason: str = Field(min_length=3, max_length=200)


class OptOutPayload(BaseActionPayload):
    pass


ACTION_SCHEMAS = {
    ActionType.REATTEMPT: ReattemptPayload,
    ActionType.UPDATE_ADDRESS: AddressPayload,
    ActionType.SWITCH_TO_PREPAID: PaymentPayload,
    ActionType.CONFIRM_RTO: RTOPayload,
    ActionType.OPT_OUT: OptOutPayload
}