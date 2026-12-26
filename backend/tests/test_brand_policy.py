import pytest

from pydantic import ValidationError

from app.schemas.actions import ActionType
from app.schemas.brand_config import BrandPolicy

from app.services.brand_policy import (
    authorize_action,
    authorize_language,
    get_default_policy,
)


def test_default_policy_allows_existing_actions():

    policy = get_default_policy()

    for action in ActionType:

        assert policy.allows_action(action)


def test_default_policy_supports_all_languages():

    policy = get_default_policy()

    assert policy.allows_language("en")
    assert policy.allows_language("hi")
    assert policy.allows_language("hinglish")
    assert policy.allows_language("ta")


def test_brand_can_restrict_prepaid():

    policy = BrandPolicy(
        allowed_actions=[
            "REATTEMPT",
            "UPDATE_ADDRESS"
        ]
    )

    decision = authorize_action(
        policy,
        "SWITCH_TO_PREPAID"
    )

    assert decision.allowed is False

    assert decision.reason == (
        "ACTION_NOT_ALLOWED_BY_BRAND"
    )


def test_allowed_action():

    policy = BrandPolicy(
        allowed_actions=[
            "REATTEMPT"
        ]
    )

    decision = authorize_action(
        policy,
        "REATTEMPT"
    )

    assert decision.allowed is True


def test_opt_out_cannot_be_disabled():

    policy = BrandPolicy(
        allowed_actions=[]
    )

    decision = authorize_action(
        policy,
        "OPT_OUT"
    )

    assert decision.allowed is True


def test_invalid_action_rejected():

    with pytest.raises(ValidationError):

        BrandPolicy(
            allowed_actions=[
                "GIVE_DISCOUNT"
            ]
        )


def test_unknown_action_not_authorized():

    policy = get_default_policy()

    result = authorize_action(
        policy,
        "UNAUTHORIZED_ACTION"
    )

    assert result.allowed is False


def test_language_restriction():

    policy = BrandPolicy(
        languages=[
            "en",
            "hi"
        ]
    )

    decision = authorize_language(
        policy,
        "ta"
    )

    assert decision.allowed is False

    assert decision.reason == (
        "LANGUAGE_NOT_SUPPORTED_BY_BRAND"
    )


def test_at_least_one_language_required():

    with pytest.raises(ValidationError):

        BrandPolicy(
            languages=[]
        )


def test_duplicate_languages_rejected():

    with pytest.raises(ValidationError):

        BrandPolicy(
            languages=[
                "en",
                "en"
            ]
        )


def test_unsupported_tone_rejected():

    with pytest.raises(ValidationError):

        BrandPolicy(
            tone="aggressive"
        )


def test_default_language_is_english():

    policy = get_default_policy()

    assert policy.default_language == "en"


def test_default_language_when_english_disabled():

    policy = BrandPolicy(
        languages=[
            "hi",
            "hinglish"
        ]
    )

    assert policy.default_language == "hi"


def test_policy_serialization():

    policy = BrandPolicy(
        tone="friendly",
        allowed_actions=[
            "REATTEMPT"
        ],
        languages=[
            "en",
            "hi"
        ]
    )

    serialized = policy.model_dump(
        mode="json"
    )

    restored = BrandPolicy.model_validate(
        serialized
    )

    assert restored == policy