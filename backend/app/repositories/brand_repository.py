"""Tenant-scoped brand configuration. Use the same lock for writes and authorization."""
import hashlib

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from pydantic import ValidationError

from app.database.models import BrandConfig
from app.schemas.actions import ActionType
from app.schemas.brand_config import BrandPolicy


class BrandPolicyDataError(ValueError):
    pass


LEGACY_ACTIONS = {
    "reattempt": "REATTEMPT",
    "address_update": "UPDATE_ADDRESS",
    "prepaid": "SWITCH_TO_PREPAID",
    "rto": "CONFIRM_RTO",
    "opt_out": "OPT_OUT",
}


def policy_from_row(row):
    if row is None:
        return BrandPolicy()
    try:
        actions = row.allowed_actions
        if not isinstance(actions, list):
            raise ValueError("Invalid actions")
        return BrandPolicy.model_validate({
            "tone": row.tone,
            "allowed_actions": [LEGACY_ACTIONS.get(a, a) for a in actions],
            "languages": row.languages,
        })
    except (ValidationError, ValueError, TypeError):
        raise BrandPolicyDataError("Invalid stored brand policy") from None


async def lock_brand_policy(session, tenant_id, brand):
    # Exact, canonical shipment brand. Serialize even when no config row exists.
    key = int.from_bytes(
        hashlib.blake2b(
            f"brand-policy:{tenant_id}:{brand}".encode("utf-8"), digest_size=8
        ).digest(),
        "big",
        signed=True,
    )
    await session.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
        {"key": key},
    )


async def get_brand_policy(session, tenant_id, brand, *, authorize=False):
    if authorize:
        await lock_brand_policy(session, tenant_id, brand)
    row = await session.scalar(
        select(BrandConfig).where(
            BrandConfig.tenant_id == tenant_id,
            BrandConfig.brand == brand,
        )
    )
    return policy_from_row(row)


async def save_brand_policy(session, tenant_id, brand, policy: BrandPolicy):
    if not isinstance(brand, str) or not brand.strip() or len(brand) > 100:
        raise ValueError("Invalid brand")
    await lock_brand_policy(session, tenant_id, brand)
    values = {
        "tone": policy.tone,
        "allowed_actions": sorted(
            {action.value for action in policy.allowed_actions} | {"OPT_OUT"}
        ),
        "languages": list(policy.languages),
    }
    statement = insert(BrandConfig).values(
        tenant_id=tenant_id, brand=brand, **values
    ).on_conflict_do_update(
        index_elements=["tenant_id", "brand"], set_=values
    )
    await session.execute(statement)
    return policy


def has_automated_actions(policy):
    return any(
        policy.allows_action(action)
        for action in ActionType if action != ActionType.OPT_OUT
    )
