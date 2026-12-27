import hashlib
import json

from sqlalchemy import select

from app.database.models import BrandConfig, Shipment
from app.repositories.brand_repository import (
    policy_from_row,
    save_brand_policy,
    lock_brand_policy,
    BrandPolicyDataError,
)
from app.schemas.brand_config import BrandPolicy
from app.schemas.brand_management import BrandPolicyUpdate
from app.services.ops_service import OpsNotFoundError, OpsConflictError


def revision_for(row):
    # Include raw stored values so corrupt and legacy rows can be repaired
    # without overwriting a simultaneous change.
    content = None if row is None else {
        "tone": row.tone,
        "allowed_actions": row.allowed_actions,
        "languages": row.languages,
    }
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def view_for(brand, row):
    revision = revision_for(row)
    try:
        policy = policy_from_row(row)
    except BrandPolicyDataError:
        return {
            "brand": brand, "configured": True, "valid": False,
            "revision": revision, "policy": None,
        }
    return {
        "brand": brand, "configured": row is not None, "valid": True,
        "revision": revision,
        "policy": {
            "tone": policy.tone,
            "allowed_actions": sorted({a.value for a in policy.allowed_actions} | {"OPT_OUT"}),
            "languages": list(policy.languages),
        },
    }


class BrandConfigService:
    def __init__(self, session_factory, tenant_id):
        self.session_factory = session_factory
        self.tenant_id = tenant_id

    async def _ensure_known_brand(self, session, brand):
        exists = await session.scalar(
            select(Shipment.id).where(
                Shipment.tenant_id == self.tenant_id,
                Shipment.brand == brand,
            ).limit(1)
        )
        if exists is None:
            raise OpsNotFoundError("Brand not found")

    async def _get_row(self, session, brand):
        return await session.scalar(
            select(BrandConfig).where(
                BrandConfig.tenant_id == self.tenant_id,
                BrandConfig.brand == brand,
            )
        )

    async def list_brands(self):
        async with self.session_factory() as session:
            names = (await session.scalars(
                select(Shipment.brand)
                .where(Shipment.tenant_id == self.tenant_id)
                .distinct().order_by(Shipment.brand)
            )).all()
            configured = set((await session.scalars(
                select(BrandConfig.brand).where(BrandConfig.tenant_id == self.tenant_id)
            )).all())
            return [{"brand": name, "configured": name in configured} for name in names]

    async def get_config(self, brand):
        async with self.session_factory() as session:
            await self._ensure_known_brand(session, brand)
            return view_for(brand, await self._get_row(session, brand))

    async def update_config(self, brand, request: BrandPolicyUpdate):
        # Only change policies for existing brands owned by this pilot tenant.
        # Reuse the same transaction lock as the executor and repository.
        async with self.session_factory.begin() as session:
            await self._ensure_known_brand(session, brand)
            await lock_brand_policy(session, self.tenant_id, brand)
            current = await self._get_row(session, brand)
            if revision_for(current) != request.expected_revision:
                raise OpsConflictError("Brand policy changed. Reload settings before saving.")

            policy = BrandPolicy.model_validate(
                request.model_dump(exclude={"expected_revision"})
            )
            await save_brand_policy(session, self.tenant_id, brand, policy)
            # Core upsert may leave a previously loaded ORM row stale.
            session.expire_all()
            stored = await self._get_row(session, brand)
            return view_for(brand, stored)
