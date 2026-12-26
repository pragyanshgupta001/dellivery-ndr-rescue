from types import SimpleNamespace

import pytest

from app.repositories.brand_repository import policy_from_row, BrandPolicyDataError
from app.agent.brand_messages import brand_opening
from app.schemas.brand_config import BrandPolicy
from app.agent.templates import get_opening_message


def test_legacy_config_compatibility():
    row = SimpleNamespace(
        tone="friendly", allowed_actions=["reattempt", "address_update", "prepaid", "rto"],
        languages=["en", "hi", "hinglish", "ta"],
    )
    policy = policy_from_row(row)
    assert policy.allows_action("SWITCH_TO_PREPAID")
    assert policy.allows_action("OPT_OUT")


def test_bad_stored_config_is_not_permissive():
    row = SimpleNamespace(tone="invalid", allowed_actions=["reattempt"], languages=["en"])
    with pytest.raises(BrandPolicyDataError):
        policy_from_row(row)


def test_default_opening_unchanged():
    original = get_opening_message("COD_NOT_READY", "en")
    assert brand_opening(BrandPolicy(), "en", original) == original


def test_restricted_opening_has_only_allowed_options():
    original = get_opening_message("COD_NOT_READY", "en")
    policy = BrandPolicy(tone="concise", allowed_actions=["REATTEMPT"])
    opening = brand_opening(policy, "en", original)
    assert "reschedule delivery" in opening
    assert "pay online" not in opening
    assert "return order" not in opening
