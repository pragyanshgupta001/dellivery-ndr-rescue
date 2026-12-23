import hashlib
import hmac

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    Tenant,
    Shipment,
    NdrEvent,
    TimelineEvent
)

from app.schemas.ndr import NdrRecord

async def get_or_create_tenant(
    session: AsyncSession,
    api_key: str,
    name: str
) -> UUID:

    fingerprint = hashlib.sha256(
        api_key.encode()
    ).hexdigest()

    statement = (
        insert(Tenant)
        .values(
            name=name,
            api_key_fingerprint=fingerprint
        )
        .on_conflict_do_nothing(
            index_elements=[
                Tenant.api_key_fingerprint
            ]
        )
        .returning(Tenant.id)
    )

    result = await session.execute(statement)

    tenant_id = result.scalar_one_or_none()

    if tenant_id is not None:
        return tenant_id

    query = select(Tenant.id).where(
        Tenant.api_key_fingerprint == fingerprint
    )

    result = await session.execute(query)

    return result.scalar_one()

def generate_customer_reference(
    tenant_id: UUID,
    phone: str,
    secret: str
) -> str:

    if not secret:
        raise ValueError(
            "Customer hash secret is not configured"
        )

    normalized_phone = "".join(
        character
        for character in phone
        if character.isdigit()
    )

    if not normalized_phone:
        raise ValueError("Invalid customer identifier")

    # Normalize Indian numbers that include +91.
    if (
        len(normalized_phone) == 12
        and normalized_phone.startswith("91")
    ):
        normalized_phone = normalized_phone[2:]

    message = (
        f"{tenant_id}:{normalized_phone}"
    ).encode()

    return hmac.new(
        secret.encode(),
        message,
        hashlib.sha256
    ).hexdigest()

async def get_or_create_shipment(
    session: AsyncSession,
    tenant_id: UUID,
    record: NdrRecord,
    customer_ref: str
) -> UUID:

    statement = (
        insert(Shipment)
        .values(
            tenant_id=tenant_id,
            awb=record.awb,
            brand=record.brand,
            status="NDR",
            payment_mode=record.payment_mode,
            cod_amount=record.cod_amount,
            customer_ref=customer_ref,
            preferred_language=(
                record.customer.preferred_language
            ),
            address=record.address.model_dump(),
            items=[
                item.model_dump()
                for item in record.items
            ]
        )
        .on_conflict_do_nothing(
            constraint="uq_shipment_tenant_awb"
        )
        .returning(Shipment.id)
    )

    result = await session.execute(statement)

    shipment_id = result.scalar_one_or_none()

    if shipment_id is not None:
        return shipment_id

    query = select(Shipment.id).where(
        Shipment.tenant_id == tenant_id,
        Shipment.awb == record.awb
    )

    result = await session.execute(query)

    return result.scalar_one()

async def import_ndr_event(
    session: AsyncSession,
    tenant_id: UUID,
    record: NdrRecord,
    customer_hash_secret: str
) -> bool:

    customer_ref = generate_customer_reference(
        tenant_id=tenant_id,
        phone=record.customer.phone.get_secret_value(),
        secret=customer_hash_secret
    )

    shipment_id = await get_or_create_shipment(
        session=session,
        tenant_id=tenant_id,
        record=record,
        customer_ref=customer_ref
    )

    statement = (
        insert(NdrEvent)
        .values(
            tenant_id=tenant_id,
            shipment_id=shipment_id,
            ndr_id=record.ndr_id,
            reason_code=record.reason_code,
            courier_remark=record.courier_remark,
            attempt_no=record.attempt_no,
            attempted_at=record.attempted_at,
            status="OPEN"
        )
        .on_conflict_do_nothing(
            constraint="uq_ndr_tenant_event"
        )
        .returning(NdrEvent.id)
    )

    result = await session.execute(statement)

    event_id = result.scalar_one_or_none()

    if event_id is None:

        # NDR event has already been imported.
        return False

    timeline = TimelineEvent(
        shipment_id=shipment_id,
        event_type="NDR_RECEIVED",
        actor="SYSTEM",
        details={
            "ndr_id": record.ndr_id,
            "reason_code": record.reason_code,
            "attempt_no": record.attempt_no
        }
    )

    session.add(timeline)

    return True

