"""Brand policy integration: real PostgreSQL, fake TMS, no external calls."""
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.core.config import settings
from app.database.base import Base
from app.database.models import Conversation, NdrEvent, TmsAction, TimelineEvent
from app.repositories.ndr_repository import get_or_create_tenant, import_ndr_event
from app.repositories.brand_repository import get_brand_policy, save_brand_policy
from app.schemas.ndr import NdrRecord
from app.schemas.brand_config import BrandPolicy
from app.schemas.actions import ActionType
from app.services.conversation_service import ConversationService
from app.services.action_executor import BrandActionDeniedError


class FakeTMS:
    def __init__(self, key):
        self.api_key = key
        self.calls = []
        self.applied = set()
        self.lose_response = False
        self.mode = "COD"
        self.opted_out = False

    async def check_pincode(self, pincode):
        return {"pincode": pincode, "valid": True, "serviceable": True}

    async def request(self, *, method, path, json, idempotency_key):
        assert method == "POST"
        self.calls.append(idempotency_key)
        if idempotency_key not in self.applied:
            self.applied.add(idempotency_key)
            if path.endswith("/payment-mode"):
                self.mode = "PREPAID"
            elif path.endswith("/opt-out"):
                self.opted_out = True
            else:
                raise AssertionError("Unexpected fake TMS action")
            if self.lose_response:
                self.lose_response = False
                raise RuntimeError("Simulated lost response")
        return {}

    async def get_shipment(self, awb):
        return {
            "awb": awb, "status": "NDR", "payment_mode": self.mode,
            "address": {"line1": "Test Address", "city": "Delhi", "pincode": "110001"},
            "next_attempt": None, "opted_out": self.opted_out,
        }


@pytest_asyncio.fixture
async def brand_context():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Test database URL not configured")
    test_url = make_url(url)
    main_url = make_url(settings.DATABASE_URL.get_secret_value())
    assert test_url.database.endswith("_test")
    assert test_url.database != main_url.database
    engine = create_async_engine(url, hide_parameters=True)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        suffix = uuid4().hex[:10]
        key = f"test_brand_{suffix}"
        record = NdrRecord.model_validate({
            "ndr_id": f"NDRTEST{suffix}", "awb": f"DLVTEST{suffix}",
            "brand": "Test Brand", "reason_code": "COD_NOT_READY",
            "courier_remark": "Cash unavailable", "attempt_no": 1,
            "attempted_at": datetime.now(timezone.utc).isoformat(),
            "payment_mode": "COD", "cod_amount": 499,
            "customer": {"name": "Test Customer", "phone": "9000000000", "preferred_language": "en"},
            "address": {"line1": "Test Address", "city": "Delhi", "pincode": "110001"},
            "items": [{"sku": "TESTSKU", "name": "Test Product", "qty": 1}],
        })
        async with factory.begin() as session:
            tenant = await get_or_create_tenant(session=session, api_key=key, name="Brand Test")
            await import_ndr_event(session=session, tenant_id=tenant, record=record, customer_hash_secret="test-secret")
            ndr = await session.scalar(select(NdrEvent).where(NdrEvent.tenant_id == tenant))
            ndr_id = ndr.id
        fake = FakeTMS(key)
        service = ConversationService(session_factory=factory, tms_client=fake)
        yield factory, tenant, ndr_id, fake, service
    finally:
        await engine.dispose()


async def configure(factory, tenant, **kwargs):
    async with factory.begin() as session:
        await save_brand_policy(session, tenant, "Test Brand", BrandPolicy(**kwargs))


async def state_of(factory, cid):
    async with factory() as session:
        return await session.get(Conversation, cid)


async def actions_of(factory, cid):
    async with factory() as session:
        return (await session.execute(
            select(TmsAction).where(TmsAction.conversation_id == cid)
        )).scalars().all()


@pytest.mark.asyncio
async def test_denied_prepaid_handoff_without_write_then_stop(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    await configure(factory, tenant, allowed_actions=["REATTEMPT"], tone="concise")
    initial = await service.start_for_ndr(ndr_id)
    assert "pay online" not in initial.messages[0].lower()
    cid = initial.conversation_id
    await service.receive_message(cid, "Can I pay online?")
    conv = await state_of(factory, cid)
    assert conv.status == "HANDOFF" and conv.human_takeover
    assert conv.agent_state["proposal"] is None
    assert not fake.calls
    assert not await actions_of(factory, cid)
    stopped = await service.receive_message(cid, "STOP")
    assert len(stopped.messages) == 1
    assert fake.opted_out
    assert (await state_of(factory, cid)).status == "OPTED_OUT"
    assert (await service.receive_message(cid, "Hello")).messages == []


@pytest.mark.asyncio
async def test_policy_change_after_proposal_prevents_new_write(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    initial = await service.start_for_ndr(ndr_id)
    cid = initial.conversation_id
    await service.receive_message(cid, "Can I pay online?")
    assert (await state_of(factory, cid)).status == "AWAITING_CONFIRMATION"
    await configure(factory, tenant, allowed_actions=["REATTEMPT"])
    await service.receive_message(cid, "Yes, correct")
    assert (await state_of(factory, cid)).status == "HANDOFF"
    assert not fake.calls
    assert not await actions_of(factory, cid)


@pytest.mark.asyncio
async def test_executor_direct_denial(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    initial = await service.start_for_ndr(ndr_id)
    cid = initial.conversation_id
    await service.receive_message(cid, "Can I pay online?")
    conv = await state_of(factory, cid)
    await configure(factory, tenant, allowed_actions=["REATTEMPT"])
    with pytest.raises(BrandActionDeniedError):
        await service.executor.execute(
            conversation_id=cid, proposal_version=conv.proposal_version,
            action_type=ActionType.SWITCH_TO_PREPAID, payload={"mode": "prepaid"},
            confirmed=True,
        )
    assert not fake.calls
    assert not await actions_of(factory, cid)


@pytest.mark.asyncio
async def test_lost_response_reconciles_even_after_policy_change(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    cid = (await service.start_for_ndr(ndr_id)).conversation_id
    await service.receive_message(cid, "Can I pay online?")
    fake.lose_response = True
    await service.receive_message(cid, "Yes, correct")
    assert (await state_of(factory, cid)).status == "ACTION_PENDING"
    assert len(fake.calls) == 1
    await configure(factory, tenant, allowed_actions=["REATTEMPT"])
    await service.resume_pending(cid)
    assert (await state_of(factory, cid)).status == "RESOLVED"
    records = await actions_of(factory, cid)
    assert len(records) == 1 and records[0].status == "SUCCEEDED"
    assert len(fake.calls) == 2 and fake.calls[0] == fake.calls[1]
    assert len(fake.applied) == 1


@pytest.mark.asyncio
async def test_brand_language_restriction(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    await configure(factory, tenant, languages=["hi"])
    initial = await service.start_for_ndr(ndr_id)
    conv = await state_of(factory, initial.conversation_id)
    assert conv.status == "HANDOFF" and conv.human_takeover
    assert not fake.calls


@pytest.mark.asyncio
async def test_policy_tenant_isolation(brand_context):
    factory, tenant, _, _, _ = brand_context
    await configure(factory, tenant, allowed_actions=["REATTEMPT"])
    async with factory.begin() as session:
        other = await get_or_create_tenant(
            session=session, api_key=f"test_other_{uuid4().hex}", name="Other Test"
        )
        first = await get_brand_policy(session, tenant, "Test Brand")
        second = await get_brand_policy(session, other, "Test Brand")
        assert not first.allows_action("SWITCH_TO_PREPAID")
        assert second.allows_action("SWITCH_TO_PREPAID")


@pytest.mark.asyncio
async def test_worker_handoff_after_language_policy_change(brand_context, monkeypatch):
    from datetime import timedelta
    from app.services.background_service import BackgroundService
    from app.database.models import Message

    factory, tenant, ndr_id, fake, service = brand_context
    cid = (await service.start_for_ndr(ndr_id)).conversation_id
    contacted = (await state_of(factory, cid)).contacted_at
    await configure(factory, tenant, languages=["hi"])
    monkeypatch.setattr(settings, "WORKER_REMINDER_MINUTES", 60)
    monkeypatch.setattr(settings, "WORKER_AUTO_RECOVER", False)
    monkeypatch.setattr(settings, "WORKER_JOB_BATCH_SIZE", 20)
    worker = BackgroundService(
        session_factory=factory, tms_client=fake, tenant_id=tenant,
        customer_hash_secret="test-secret", conversation_service=service,
    )
    due = contacted + timedelta(minutes=60)
    await worker.seed_jobs(contacted)
    await worker.process_due_jobs(due)
    conv = await state_of(factory, cid)
    assert conv.status == "HANDOFF" and conv.human_takeover
    assert not conv.reminder_sent
    async with factory() as session:
        messages = (await session.execute(
            select(Message).where(Message.conversation_id == cid)
        )).scalars().all()
        assert len(messages) == 1
    assert not fake.calls


@pytest.mark.asyncio
async def test_policy_changes_between_confirmation_and_durable_prepare(brand_context):
    factory, tenant, ndr_id, fake, service = brand_context
    cid = (await service.start_for_ndr(ndr_id)).conversation_id
    await service.receive_message(cid, "Can I pay online?")
    # Simulate the service's exact commit boundary before action execution.
    messages, action = await service._process_turn(cid, "Yes, correct")
    assert action is not None and messages == []
    assert (await state_of(factory, cid)).status == "ACTION_PENDING"
    await configure(factory, tenant, allowed_actions=["REATTEMPT"])
    await service._execute_action(cid, action)
    conv = await state_of(factory, cid)
    assert conv.status == "HANDOFF" and conv.human_takeover
    assert conv.agent_state["proposal"] is None
    assert not fake.calls
    assert not await actions_of(factory, cid)
