import asyncio
import os

from uuid import uuid4

import pytest

from sqlalchemy import select, func

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine
)

from app.database.models import NdrEvent, Shipment

from app.schemas.ndr import NdrRecord

from app.repositories.ndr_repository import (
    get_or_create_tenant,
    import_ndr_event
)


def test_ingestion_deduplication_and_tenant_isolation():

    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:

        pytest.skip(
            "Dedicated test database not configured"
        )

    record = NdrRecord.model_validate({
        "ndr_id": "TEST-NDR-001",
        "awb": "TEST-AWB-001",
        "brand": "Test Brand",
        "reason_code": "ADDRESS_ISSUE",
        "courier_remark": "Address incomplete",
        "attempt_no": 1,
        "attempted_at": "2026-12-19T10:00:00Z",
        "payment_mode": "COD",
        "cod_amount": 499,
        "customer": {
            "phone": "9000000000",
            "preferred_language": "en"
        },
        "address": {
            "line1": "Synthetic test address",
            "city": "Delhi",
            "pincode": "110001"
        },
        "items": []
    })

    async def run():

        engine = create_async_engine(
            database_url,
            hide_parameters=True
        )

        try:

            async with engine.connect() as connection:

                transaction = await connection.begin()

                try:

                    async with AsyncSession(
                        bind=connection
                    ) as session:

                        tenant_a = await get_or_create_tenant(
                            session,
                            f"test-key-{uuid4()}",
                            "Test tenant A"
                        )

                        tenant_b = await get_or_create_tenant(
                            session,
                            f"test-key-{uuid4()}",
                            "Test tenant B"
                        )

                        first_import = await import_ndr_event(
                            session,
                            tenant_a,
                            record,
                            "synthetic-test-secret"
                        )

                        second_import = await import_ndr_event(
                            session,
                            tenant_a,
                            record,
                            "synthetic-test-secret"
                        )

                        other_tenant_import = (
                            await import_ndr_event(
                                session,
                                tenant_b,
                                record,
                                "synthetic-test-secret"
                            )
                        )

                        assert first_import is True

                        assert second_import is False

                        assert other_tenant_import is True

                        ndr_count = await session.scalar(
                            select(func.count())
                            .select_from(NdrEvent)
                            .where(
                                NdrEvent.tenant_id == tenant_a
                            )
                        )

                        shipment_count = (
                            await session.scalar(
                                select(func.count())
                                .select_from(Shipment)
                                .where(
                                    Shipment.tenant_id
                                    == tenant_a
                                )
                            )
                        )

                        assert ndr_count == 1

                        assert shipment_count == 1

                finally:

                    if transaction.is_active:
                        await transaction.rollback()

        finally:

            await engine.dispose()

    asyncio.run(run())