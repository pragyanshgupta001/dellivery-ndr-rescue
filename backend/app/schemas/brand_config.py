from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)

from app.agent.state import Language
from app.schemas.actions import ActionType


BrandTone = Literal[
    "professional",
    "friendly",
    "concise"
]


DEFAULT_ACTIONS = frozenset({
    ActionType.REATTEMPT,
    ActionType.UPDATE_ADDRESS,
    ActionType.SWITCH_TO_PREPAID,
    ActionType.CONFIRM_RTO,
    ActionType.OPT_OUT,
})


DEFAULT_LANGUAGES = (
    "en",
    "hi",
    "hinglish",
    "ta"
)


class BrandPolicy(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True
    )

    tone: BrandTone = "professional"

    allowed_actions: frozenset[ActionType] = Field(
        default_factory=lambda: DEFAULT_ACTIONS
    )

    languages: tuple[Language, ...] = Field(
        default=DEFAULT_LANGUAGES,
        min_length=1
    )

    @field_validator("languages")
    @classmethod
    def validate_languages(
        cls,
        languages
    ):

        if len(set(languages)) != len(languages):

            raise ValueError(
                "Duplicate languages are not allowed"
            )

        return languages

    def allows_action(
        self,
        action: ActionType | str
    ) -> bool:

        try:

            action = ActionType(action)

        except (ValueError, TypeError):

            return False

        # Opt-out compliance cannot be disabled
        # by an individual brand.
        if action == ActionType.OPT_OUT:

            return True

        return action in self.allowed_actions

    def allows_language(
        self,
        language: str
    ) -> bool:

        return language in self.languages

    @property
    def default_language(self) -> Language:

        if "en" in self.languages:

            return "en"

        return self.languages[0]