from pydantic import BaseModel, Field

from app.agent.state import Language
from app.schemas.actions import ActionType
from app.schemas.brand_config import BrandPolicy, BrandTone


class BrandSummary(BaseModel):
    brand: str
    configured: bool


class BrandPolicyView(BaseModel):
    tone: BrandTone
    allowed_actions: list[ActionType]
    languages: list[Language]


class BrandConfigView(BaseModel):
    brand: str
    configured: bool
    valid: bool
    revision: str
    policy: BrandPolicyView | None


class BrandPolicyUpdate(BrandPolicy):
    # A PUT is a complete policy, not an implicit partial update.
    tone: BrandTone
    allowed_actions: frozenset[ActionType]
    languages: tuple[Language, ...] = Field(min_length=1)
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
