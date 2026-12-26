import os
from pathlib import Path

from uuid import uuid4
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from sqlalchemy import select
from sqlalchemy.engine import make_url

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker
)

from app.core.config import settings

from app.database.base import Base

from app.database.models import (
    Conversation,
    Message,
    NdrEvent,
    ScheduledJob,
    Shipment,
    TimelineEvent
)

from app.repositories.ndr_repository import (
    get_or_create_tenant,
    import_ndr_event
)

from app.schemas.ndr import NdrRecord

from app.services.background_service import (
    BackgroundService,
    utc_now,
    reminder_text
)

from app.services.ops_service import (
    OpsService,
    OpsNotFoundError,
    OpsConflictError
)

from app.database.models import TmsAction
from app.agent.templates import get_opening_message
from evaluation.dataset import load_dataset

class FakeTMS:

    def __init__(
        self,
        api_key
    ):

        self.api_key = api_key

    async def get_shipment(
        self,
        awb
    ):

        return {
            "awb": awb,
            "status": "NDR",
            "opted_out": False
        }

    async def check_pincode(
        self,
        pincode
    ):

        return {
            "pincode": pincode,
            "valid": True,
            "serviceable": True
        }


@pytest_asyncio.fixture
async def worker_context(
    monkeypatch, request
):

    case = getattr(request, "param", None)

    database_url = os.getenv(
        "TEST_DATABASE_URL"
    )

    if not database_url:

        pytest.skip(
            "Test database URL not configured"
        )

    test_url = make_url(database_url)

    main_url = make_url(
        settings.DATABASE_URL.get_secret_value()
    )

    assert test_url.database.endswith("_test")
    assert test_url.database != main_url.database

    engine = create_async_engine(
        database_url,
        hide_parameters=True
    )

    try:

        async with engine.begin() as connection:

            await connection.run_sync(
                Base.metadata.create_all
            )

        session_factory = async_sessionmaker(
            engine,
            expire_on_commit=False
        )

        monkeypatch.setattr(
            settings,
            "WORKER_REMINDER_MINUTES",
            1
        )

        monkeypatch.setattr(
            settings,
            "WORKER_HANDOFF_MINUTES",
            1
        )

        monkeypatch.setattr(
            settings,
            "WORKER_AUTO_RECOVER",
            True
        )

        suffix = uuid4().hex[:10]

        api_key = f"test_worker_{suffix}"

        record = NdrRecord.model_validate({
            "ndr_id": f"NDRTEST{suffix}",
            "awb": f"DLVTEST{suffix}",
            "brand": case.brand if case else "Test Brand",
            "reason_code": case.reason_code if case else "CUSTOMER_NOT_REACHABLE",
            "courier_remark": "Customer unavailable",
            "attempt_no": 1,
            "attempted_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "payment_mode": "COD",
            "cod_amount": 499,
            "customer": {
                "name": "Test Customer",
                "phone": "9000000000",
                "preferred_language": case.language if case else "en"
            },
            "address": {
                "line1": "Test Address",
                "city": case.city if case else "Delhi",
                "pincode": "110001"
            },
            "items": [
                {
                    "sku": "TESTSKU",
                    "name": "Test Product",
                    "qty": 1
                }
            ]
        })

        async with (
            session_factory.begin()
            as session
        ):

            tenant_id = await get_or_create_tenant(
                session=session,
                api_key=api_key,
                name="Worker Test"
            )

            await import_ndr_event(
                session=session,
                tenant_id=tenant_id,
                record=record,
                customer_hash_secret="test-secret"
            )

            ndr = (
                await session.execute(
                    select(NdrEvent).where(
                        NdrEvent.tenant_id
                        == tenant_id,
                        NdrEvent.ndr_id
                        == record.ndr_id
                    )
                )
            ).scalar_one()

            ndr_event_id = ndr.id

        worker = BackgroundService(
            session_factory=session_factory,
            tms_client=FakeTMS(api_key),
            tenant_id=tenant_id,
            customer_hash_secret="test-secret"
        )

        # The dataset test reads metadata only; no gold outcome is passed to the worker.
        yield (
            worker,
            session_factory,
            ndr_event_id
        )

    finally:

        await engine.dispose()


async def get_conversation(
    session_factory,
    ndr_event_id
):

    async with session_factory() as session:

        return (
            await session.execute(
                select(Conversation).where(
                    Conversation.ndr_event_id
                    == ndr_event_id
                )
            )
        ).scalar_one()

@pytest.mark.asyncio
async def test_reminder_and_handoff(
    worker_context
):

    worker, factory, ndr_id = worker_context

    assert (
        await worker.activate_pending_ndrs()
    ) == 1

    # Activating the same NDR again
    # must not create another conversation.
    assert (
        await worker.activate_pending_ndrs()
    ) == 0

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    now = utc_now() + timedelta(
        minutes=2
    )

    # Simulate the reminder becoming due.
    await worker.seed_jobs(now)

    await worker.process_due_jobs(now)

    # Try processing again.
    await worker.seed_jobs(now)

    await worker.process_due_jobs(now)

    async with factory() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        messages = (
            await session.execute(
                select(Message)
                .where(
                    Message.conversation_id
                    == conversation_id
                )
            )
        ).scalars().all()

        assert conversation.reminder_sent is True

        # One opening message and one reminder.
        assert len(messages) == 2

    # Simulate another two minutes without reply.
    await worker.process_due_jobs(
        now + timedelta(minutes=2)
    )

    async with factory() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        assert conversation.status == "HANDOFF"

        assert conversation.human_takeover is True

        assert conversation.resolved_at is None

@pytest.mark.asyncio
async def test_customer_reply_cancels_reminder(
    worker_context
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    now = utc_now() + timedelta(
        minutes=2
    )

    await worker.seed_jobs(now)

    # Simulate a persisted incoming customer message.
    async with factory.begin() as session:

        session.add(
            Message(
                conversation_id=conversation_id,
                sender="CUSTOMER",
                text="Hello",
                masked_text="Hello",
                language="en"
            )
        )

    await worker.process_due_jobs(now)

    async with factory() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        reminder_job = (
            await session.execute(
                select(ScheduledJob)
                .where(
                    ScheduledJob.conversation_id
                    == conversation_id,
                    ScheduledJob.job_type
                    == "REMINDER"
                )
            )
        ).scalar_one()

        assert reminder_job.status == "CANCELLED"

        assert conversation.reminder_sent is False

@pytest.mark.asyncio
async def test_pending_action_recovery(
    worker_context,
    monkeypatch
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    # Simulate a confirmed action whose
    # TMS response was previously lost.
    async with factory.begin() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        conversation.status = "ACTION_PENDING"

        conversation.proposal_version = 1

        conversation.agent_state = {
            **conversation.agent_state,
            "stage": "CONFIRMED",
            "proposal_version": 1,
            "proposal": {
                "version": 1,
                "action_type": "REATTEMPT",
                "payload": {}
            },
            "execution_completed": False
        }

    calls = []

    async def fake_resume_pending(cid):

        calls.append(cid)

        # First recovery attempt remains uncertain.
        if len(calls) == 1:

            return

        # Second recovery attempt succeeds.
        async with factory.begin() as session:

            conversation = await session.get(
                Conversation,
                cid
            )

            conversation.agent_state = {
                **conversation.agent_state,
                "stage": "CLOSED",
                "execution_completed": True
            }

            conversation.status = "RESOLVED"

    monkeypatch.setattr(
        worker.conversations,
        "resume_pending",
        fake_resume_pending
    )

    now = utc_now()

    await worker.seed_jobs(now)

    await worker.process_due_jobs(now)

    assert len(calls) == 1

    later = now + timedelta(
        minutes=5
    )

    await worker.process_due_jobs(later)

    assert len(calls) == 2

    # Completed jobs must not be retried again.
    await worker.seed_jobs(later)

    await worker.process_due_jobs(
        later + timedelta(minutes=5)
    )

    assert len(calls) == 2

    async with factory() as session:

        job = (
            await session.execute(
                select(ScheduledJob)
                .where(
                    ScheduledJob.conversation_id
                    == conversation_id,
                    ScheduledJob.job_type
                    == "RECOVER_ACTION:1"
                )
            )
        ).scalar_one()

        assert job.status == "DONE"

        assert job.attempts == 2

@pytest.mark.asyncio
async def test_ops_metrics_and_filters(
    worker_context
):

    worker, factory, ndr_id = worker_context

    service = OpsService(
        session_factory=factory,
        tenant_id=worker.tenant_id,
        conversation_service=worker.conversations
    )

    # NDR exists, but customer has not yet
    # been contacted.
    metrics = await service.get_metrics()

    assert metrics["total_ndrs"] == 1

    assert metrics["contacted"] == 0

    result = await service.list_ndrs(
        status="UNCONTACTED"
    )

    assert result["total"] == 1

    await worker.activate_pending_ndrs()

    metrics = await service.get_metrics()

    assert metrics["contacted"] == 1

    assert metrics["resolved"] == 0

    assert metrics["rescued"] == 0

    result = await service.list_ndrs(
        status="ACTIVE"
    )

    assert result["total"] == 1

    assert result["items"][0][
        "conversation_id"
    ] is not None

@pytest.mark.asyncio
async def test_ops_human_takeover(
    worker_context
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    service = OpsService(
        session_factory=factory,
        tenant_id=worker.tenant_id,
        conversation_service=worker.conversations
    )

    result = await service.takeover(
        conversation_id
    )

    assert result[
        "human_takeover"
    ] is True

    assert result["status"] == "HANDOFF"

    message = await service.send_human_message(
        conversation_id,
        "Hello, how can I help you?"
    )

    assert message["sender"] == "HUMAN"

    # Customer messages should be persisted,
    # but the AI must not respond during takeover.
    result = await service.send_customer_message(
        conversation_id,
        "Hello"
    )

    assert result.messages == []

    chat = await service.get_chat(
        conversation_id
    )

    assert len(chat["messages"]) == 3

    assert chat["messages"][-1][
        "sender"
    ] == "CUSTOMER"

    result = await service.release(
        conversation_id
    )

    assert result[
        "human_takeover"
    ] is False

    assert result["status"] == "ACTIVE"

    with pytest.raises(
        OpsConflictError
    ):

        await service.send_human_message(
            conversation_id,
            "Another operator message"
        )

@pytest.mark.asyncio
async def test_ops_tenant_isolation(
    worker_context
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    service = OpsService(
        session_factory=factory,
        tenant_id=uuid4(),
        conversation_service=worker.conversations
    )

    with pytest.raises(
        OpsNotFoundError
    ):

        await service.get_conversation(
            conversation.id
        )

    with pytest.raises(
        OpsNotFoundError
    ):

        await service.takeover(
            conversation.id
        )

    result = await service.list_ndrs()

    assert result["total"] == 0

@pytest.mark.asyncio
async def test_ops_cannot_contact_opted_out_customer(
    worker_context
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    service = OpsService(
        session_factory=factory,
        tenant_id=worker.tenant_id,
        conversation_service=worker.conversations
    )

    await service.takeover(
        conversation_id
    )

    # Simulate a customer whose opt-out
    # has already been persisted.
    async with factory.begin() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        conversation.opted_out = True

    with pytest.raises(
        OpsConflictError
    ):

        await service.send_human_message(
            conversation_id,
            "Hello"
        )

    with pytest.raises(
        OpsConflictError
    ):

        await service.release(
            conversation_id
        )

@pytest.mark.asyncio
async def test_ops_counts_confirmed_recovery(
    worker_context
):

    worker, factory, ndr_id = worker_context

    await worker.activate_pending_ndrs()

    conversation = await get_conversation(
        factory,
        ndr_id
    )

    conversation_id = conversation.id

    service = OpsService(
        session_factory=factory,
        tenant_id=worker.tenant_id,
        conversation_service=worker.conversations
    )

    async with factory.begin() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        conversation.status = "ACTION_PENDING"

        conversation.proposal_version = 1

        action = TmsAction(
            conversation_id=conversation.id,
            proposal_version=1,

            action_type="REATTEMPT",

            idempotency_key=uuid4().hex * 2,
            payload_hash="a" * 64,

            payload={},

            status="UNKNOWN",
            attempts=1
        )

        session.add(action)

        await session.flush()

        action_id = action.id

    # Unknown actions must not be counted
    # as rescued shipments.
    metrics = await service.get_metrics()

    assert metrics["rescued"] == 0

    assert metrics["pending_actions"] == 1

    # Pending confirmed actions cannot be
    # discarded during ordinary human takeover.
    with pytest.raises(
        OpsConflictError
    ):

        await service.takeover(
            conversation_id
        )

    async with factory.begin() as session:

        conversation = await session.get(
            Conversation,
            conversation_id
        )

        action = await session.get(
            TmsAction,
            action_id
        )

        action.status = "SUCCEEDED"

        action.completed_at = utc_now()

        conversation.status = "RESOLVED"

        conversation.resolved_at = (
            conversation.contacted_at
            + timedelta(minutes=15)
        )

    metrics = await service.get_metrics()

    assert metrics["rescued"] == 1

    assert metrics["resolved"] == 1

    assert metrics["rescued_pct"] == 100.0

    assert metrics["pending_actions"] == 0

    assert metrics[
        "average_resolution_minutes"
    ] == 15.0

    assert metrics[
        "median_resolution_minutes"
    ] == 15.0


def _no_reply_cases():
    dataset = Path(__file__).resolve().parents[3] / "data" / "private" / "sample_conversations.jsonl"
    if not dataset.is_file():
        return [
            pytest.param(
                None,
                marks=pytest.mark.skip(reason="Private pilot dataset not available"),
                id="dataset_missing",
            )
        ]

    cases = [
        case for case in load_dataset(dataset)
        if case.gold["action"] == "no_reply"
    ]
    if len(cases) != 21:
        raise ValueError("Expected 21 no-reply cases in the pilot dataset")

    return [
        pytest.param(case, id=case.conversation_id)
        for case in cases
    ]


async def _no_reply_snapshot(factory, conversation_id, ndr_id):
    async with factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        ndr = await session.get(NdrEvent, ndr_id)
        shipment = await session.get(Shipment, ndr.shipment_id)

        messages = (
            await session.execute(
                select(Message).where(
                    Message.conversation_id == conversation_id
                ).order_by(Message.created_at, Message.id)
            )
        ).scalars().all()

        jobs = (
            await session.execute(
                select(ScheduledJob).where(
                    ScheduledJob.conversation_id == conversation_id
                )
            )
        ).scalars().all()

        events = (
            await session.execute(
                select(TimelineEvent.event_type).where(
                    TimelineEvent.shipment_id == shipment.id
                )
            )
        ).scalars().all()

        actions = (
            await session.execute(
                select(TmsAction.id).where(
                    TmsAction.conversation_id == conversation_id
                )
            )
        ).scalars().all()

        return {
            "status": conversation.status,
            "stage": conversation.agent_state.get("stage"),
            "language": conversation.language,
            "reminder_sent": conversation.reminder_sent,
            "human_takeover": conversation.human_takeover,
            "resolved_at": conversation.resolved_at,
            "ndr_status": ndr.status,
            "shipment_status": shipment.status,
            "messages": [(m.sender, m.language, m.text) for m in messages],
            "jobs": {j.job_type: (j.status, j.attempts) for j in jobs},
            "job_count": len(jobs),
            "events": list(events),
            "action_count": len(actions),
        }


@pytest.mark.asyncio
@pytest.mark.parametrize("worker_context", _no_reply_cases(), indirect=True)
async def test_dataset_no_reply(worker_context, monkeypatch, request):
    """Run the real scheduler/DB workflow for each silent customer."""
    worker, factory, ndr_id = worker_context
    case = request.node.callspec.params["worker_context"]

    # Use the pilot policy, but advance the scheduler clock rather than sleep.
    monkeypatch.setattr(settings, "WORKER_REMINDER_MINUTES", 60)
    monkeypatch.setattr(settings, "WORKER_HANDOFF_MINUTES", 60)
    monkeypatch.setattr(settings, "WORKER_AUTO_RECOVER", False)
    monkeypatch.setattr(settings, "WORKER_CONTACT_BATCH_SIZE", 5)
    monkeypatch.setattr(settings, "WORKER_JOB_BATCH_SIZE", 20)

    assert await worker.activate_pending_ndrs() == 1
    assert await worker.activate_pending_ndrs() == 0
    conversation = await get_conversation(factory, ndr_id)
    cid = conversation.id

    async with factory() as session:
        ndr = await session.get(NdrEvent, ndr_id)
        shipment = await session.get(Shipment, ndr.shipment_id)
        language = shipment.preferred_language
        reason_code = ndr.reason_code

    contacted = conversation.contacted_at
    assert contacted is not None
    assert language == case.language
    assert reason_code == case.reason_code
    assert conversation.language == language
    due = contacted + timedelta(minutes=60)
    handoff_due = due + timedelta(minutes=60)

    # No early reminder.
    await worker.seed_jobs(contacted)
    await worker.process_due_jobs(due - timedelta(seconds=1))
    initial = await _no_reply_snapshot(factory, cid, ndr_id)
    assert initial["status"] == "ACTIVE"
    assert initial["reminder_sent"] is False
    assert initial["messages"] == [
        ("AGENT", language, get_opening_message(reason_code, language))
    ]
    assert initial["jobs"] == {"REMINDER": ("PENDING", 0)}

    # Exactly one reminder, idempotent across repeated worker ticks.
    for _ in range(2):
        await worker.seed_jobs(due)
        await worker.process_due_jobs(due)
    reminded = await _no_reply_snapshot(factory, cid, ndr_id)
    assert reminded["status"] == "ACTIVE"
    assert reminded["reminder_sent"] is True
    assert reminded["messages"] == [
        *initial["messages"],
        ("AGENT", language, reminder_text(language)),
    ]
    assert reminded["jobs"] == {
        "REMINDER": ("DONE", 1),
        "NO_REPLY_HANDOFF": ("PENDING", 0),
    }
    assert reminded["events"].count("REMINDER_SENT") == 1

    await worker.process_due_jobs(handoff_due - timedelta(seconds=1))
    before = await _no_reply_snapshot(factory, cid, ndr_id)
    assert before["status"] == "ACTIVE"
    assert before["messages"] == reminded["messages"]

    # Handoff, then verify repeated ticks never send further messages.
    await worker.process_due_jobs(handoff_due)
    for tick in (handoff_due, handoff_due + timedelta(days=1)):
        await worker.seed_jobs(tick)
        await worker.process_due_jobs(tick)
    final = await _no_reply_snapshot(factory, cid, ndr_id)

    assert final["status"] == "HANDOFF"
    assert final["stage"] == "HANDOFF"
    assert final["human_takeover"] is True
    assert final["resolved_at"] is None
    assert final["reminder_sent"] is True
    assert final["messages"] == reminded["messages"]
    assert final["jobs"] == {
        "REMINDER": ("DONE", 1),
        "NO_REPLY_HANDOFF": ("DONE", 1),
    }
    assert final["job_count"] == 2
    assert final["events"].count("REMINDER_SENT") == 1
    assert final["events"].count("NO_REPLY_ESCALATED") == 1
    assert final["action_count"] == 0
    assert final["ndr_status"] == "OPEN"
    assert final["shipment_status"] == "NDR"
