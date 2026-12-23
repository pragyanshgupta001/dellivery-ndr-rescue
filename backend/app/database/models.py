from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    String,
    Integer,
    Boolean,
    DateTime,
    Text,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
    Uuid,
    func
)

from sqlalchemy.dialects.postgresql import JSONB

from sqlalchemy.orm import (
    Mapped,
    mapped_column
)

from app.database.base import Base


class Tenant(Base):

    __tablename__ = "tenants"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    api_key_fingerprint: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class Shipment(Base):

    __tablename__ = "shipments"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "awb",
            name="uq_shipment_tenant_awb"
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            name="uq_shipment_tenant_id"
        ),
        CheckConstraint(
            "cod_amount >= 0",
            name="ck_shipment_cod_amount"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id"),
        index=True
    )

    awb: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    brand: Mapped[str] = mapped_column(
        String(100),
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="NDR",
        index=True
    )

    payment_mode: Mapped[str] = mapped_column(
        String(20)
    )

    cod_amount: Mapped[int] = mapped_column(
        Integer
    )

    customer_ref: Mapped[str] = mapped_column(
        String(64),
        index=True
    )

    preferred_language: Mapped[str | None] = (
        mapped_column(String(20), nullable=True)
    )

    address: Mapped[dict] = mapped_column(
        JSONB
    )

    items: Mapped[list] = mapped_column(
        JSONB,
        default=list
    )

    next_attempt: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True
    )

    opted_out: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


class NdrEvent(Base):

    __tablename__ = "ndr_events"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "ndr_id",
            name="uq_ndr_tenant_event"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "shipment_id"],
            ["shipments.tenant_id", "shipments.id"]
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        index=True
    )

    shipment_id: Mapped[UUID] = mapped_column(
        Uuid,
        index=True
    )

    ndr_id: Mapped[str] = mapped_column(
        String(100)
    )

    reason_code: Mapped[str] = mapped_column(
        String(80),
        index=True
    )

    courier_remark: Mapped[str] = mapped_column(
        Text
    )

    attempt_no: Mapped[int] = mapped_column(
        Integer
    )

    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="OPEN"
    )

    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )