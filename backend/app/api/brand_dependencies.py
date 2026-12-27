"""Database-only ops configuration service; no TMS or Redis client needed."""
import hashlib

from app.api.demo_access import PublicDemoService

from fastapi import HTTPException, Request
from sqlalchemy import select

from app.core.config import settings
from app.database.models import Tenant
from app.services.brand_config_service import BrandConfigService


async def get_brand_config_service(request: Request):
    if getattr(request.state, "public_demo", False):
        return PublicDemoService()
    key = settings.TMS_API_KEY.get_secret_value()
    if not key:
        raise HTTPException(503, "Pilot tenant is not configured")
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise HTTPException(503, "Database is not configured")
    fingerprint = hashlib.sha256(key.encode("utf-8")).hexdigest()
    async with factory() as session:
        tenant_id = await session.scalar(
            select(Tenant.id).where(Tenant.api_key_fingerprint == fingerprint)
        )
    if tenant_id is None:
        raise HTTPException(503, "Pilot tenant has not been imported")
    return BrandConfigService(factory, tenant_id)
