"""Optional real PostgreSQL test. Uses a fresh temporary schema, never the TMS."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.models import BrandConfig, Shipment, Tenant
from app.schemas.brand_management import BrandPolicyUpdate
from app.services.brand_config_service import BrandConfigService
from app.services.ops_service import OpsConflictError, OpsNotFoundError


@pytest.mark.asyncio
async def test_brand_management_postgresql():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a disposable PostgreSQL test database")
    if not url.startswith("postgresql+asyncpg://"):
        pytest.fail("TEST_DATABASE_URL must use postgresql+asyncpg://")
    schema = "brand_test_" + uuid4().hex
    admin = create_async_engine(url, hide_parameters=True)
    scoped = None
    try:
        async with admin.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        scoped = create_async_engine(
            url, hide_parameters=True,
            connect_args={"server_settings": {"search_path": schema}},
        )
        async with scoped.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(scoped, expire_on_commit=False)
        async with factory.begin() as session:
            first = Tenant(name="Brand test A", api_key_fingerprint=uuid4().hex * 2)
            second = Tenant(name="Brand test B", api_key_fingerprint=uuid4().hex * 2)
            session.add_all([first, second])
            await session.flush()
            session.add(Shipment(
                tenant_id=first.id, awb="test-awb", brand="Test Brand",
                payment_mode="COD", cod_amount=10, customer_ref="a" * 64,
                address={}, items=[],
            ))
        svc = BrandConfigService(factory, first.id)
        other = BrandConfigService(factory, second.id)
        assert await svc.list_brands() == [{"brand": "Test Brand", "configured": False}]
        assert await other.list_brands() == []
        initial = await svc.get_config("Test Brand")
        assert initial["valid"] and not initial["configured"]

        def update(revision, **overrides):
            return BrandPolicyUpdate.model_validate({
                "tone": "friendly", "allowed_actions": ["REATTEMPT"],
                "languages": ["hi", "en"], "expected_revision": revision,
                **overrides,
            })

        request = update(initial["revision"])
        saved = await svc.update_config("Test Brand", request)
        assert saved["configured"] and saved["valid"]
        assert saved["revision"] != initial["revision"]
        assert saved["policy"]["allowed_actions"] == ["OPT_OUT", "REATTEMPT"]
        assert saved == await svc.get_config("Test Brand")
        with pytest.raises(OpsConflictError):
            await svc.update_config("Test Brand", request)
        with pytest.raises(OpsNotFoundError):
            await other.get_config("Test Brand")
        with pytest.raises(OpsNotFoundError):
            await other.update_config("Test Brand", request)
        # A corrupt legacy policy is visible, but never interpreted as permissive.
        async with factory.begin() as session:
            row = await session.scalar(select(BrandConfig).where(
                BrandConfig.tenant_id == first.id, BrandConfig.brand == "Test Brand",
            ))
            row.tone = "invalid"
        invalid = await svc.get_config("Test Brand")
        assert not invalid["valid"] and invalid["policy"] is None
        repaired = await svc.update_config("Test Brand", update(invalid["revision"], allowed_actions=[]))
        assert repaired["valid"]
        assert repaired["policy"]["allowed_actions"] == ["OPT_OUT"]
    finally:
        if scoped is not None:
            await scoped.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await admin.dispose()
