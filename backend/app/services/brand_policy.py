from dataclasses import dataclass

from app.schemas.actions import ActionType

from app.schemas.brand_config import (
    BrandPolicy
)


@dataclass(frozen=True)
class PolicyDecision:

    allowed: bool

    reason: str | None = None


def authorize_action(
    policy: BrandPolicy,
    action: ActionType | str
) -> PolicyDecision:

    if policy.allows_action(action):

        return PolicyDecision(
            allowed=True
        )

    return PolicyDecision(
        allowed=False,
        reason="ACTION_NOT_ALLOWED_BY_BRAND"
    )


def authorize_language(
    policy: BrandPolicy,
    language: str
) -> PolicyDecision:

    if policy.allows_language(language):

        return PolicyDecision(
            allowed=True
        )

    return PolicyDecision(
        allowed=False,
        reason="LANGUAGE_NOT_SUPPORTED_BY_BRAND"
    )


def get_default_policy() -> BrandPolicy:

    return BrandPolicy()