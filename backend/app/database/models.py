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

from uuid import UUID as PythonUUID
from sqlalchemy.dialects.postgresql import UUID as PGUUID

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

class Conversation(Base):

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    ndr_event_id: Mapped[UUID] = mapped_column(
        ForeignKey("ndr_events.id"),
        unique=True
    )

    language: Mapped[str] = mapped_column(
        String(20),
        default="en"
    )

    status: Mapped[str] = mapped_column(
        String(40),
        default="PENDING",
        index=True
    )

    intent: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    outcome: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    agent_state: Mapped[dict] = mapped_column(
        JSONB,
        default=dict
    )

    proposal_version: Mapped[int] = mapped_column(
        Integer,
        default=0
    )

    reminder_sent: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    human_takeover: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    opted_out: Mapped[bool] = mapped_column(
        Boolean,
        default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    contacted_at: Mapped[datetime | None] = (
        mapped_column(
            DateTime(timezone=True),
            nullable=True
        )
    )

    resolved_at: Mapped[datetime | None] = (
        mapped_column(
            DateTime(timezone=True),
            nullable=True
        )
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

class Message(Base):

    __tablename__ = "messages"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id"),
        index=True
    )

    sender: Mapped[str] = mapped_column(
        String(20)
    )

    text: Mapped[str] = mapped_column(
        Text
    )

    masked_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    language: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class TmsAction(Base):

    __tablename__ = "tms_actions"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "proposal_version",
            name="uq_action_confirmed_proposal"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id"),
        index=True
    )

    proposal_version: Mapped[int] = mapped_column(
        Integer
    )

    action_type: Mapped[str] = mapped_column(
        String(50)
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(100),
        unique=True
    )

    payload: Mapped[dict] = mapped_column(
        JSONB
    )

    payload_hash: Mapped[str] = mapped_column(
        String(64)
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        index=True
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0
    )

    response_metadata: Mapped[dict | None] = (
        mapped_column(JSONB, nullable=True)
    )

    error_code: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    completed_at: Mapped[datetime | None] = (
        mapped_column(
            DateTime(timezone=True),
            nullable=True
        )
    )

class TimelineEvent(Base):

    __tablename__ = "timeline_events"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    shipment_id: Mapped[UUID] = mapped_column(
        ForeignKey("shipments.id"),
        index=True
    )

    event_type: Mapped[str] = mapped_column(
        String(80)
    )

    actor: Mapped[str] = mapped_column(
        String(30)
    )

    details: Mapped[dict] = mapped_column(
        JSONB,
        default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class OptOut(Base):

    __tablename__ = "opt_outs"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "customer_ref",
            name="uq_tenant_customer_opt_out"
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

    customer_ref: Mapped[str] = mapped_column(
        String(64)
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class ScheduledJob(Base):

    __tablename__ = "scheduled_jobs"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "job_type",
            name="uq_conversation_job_type"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id"),
        index=True
    )

    job_type: Mapped[str] = mapped_column(
        String(40)
    )

    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="PENDING",
        index=True
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class BrandConfig(Base):

    __tablename__ = "brand_configs"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "brand",
            name="uq_tenant_brand_config"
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

    brand: Mapped[str] = mapped_column(
        String(100)
    )

    tone: Mapped[str] = mapped_column(
        String(50),
        default="friendly"
    )

    allowed_actions: Mapped[list] = mapped_column(
        JSONB,
        default=lambda: [
            "reattempt",
            "address_update",
            "prepaid",
            "rto"
        ]
    )

    languages: Mapped[list] = mapped_column(
        JSONB,
        default=lambda: [
            "en",
            "hi",
            "hinglish",
            "ta"
        ]
    )

class EvalCredential(Base):

    __tablename__ = "eval_credentials"

    conversation_id: Mapped[PythonUUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey(
            "conversations.id",
            ondelete="CASCADE"
        ),
        primary_key=True
    )

    encrypted_api_key: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )