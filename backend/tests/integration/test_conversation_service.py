import hashlib
import os

from datetime import datetime, timezone, timedelta

from uuid import uuid4

import httpx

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
    Tenant,
    Shipment,
    NdrEvent,
    Conversation,
    Message,
    TmsAction,
    OptOut
)

from app.agent.graph import (
    build_graph,
    fallback_intent
)

from app.agent.state import (
    IntentDecision,
    ClassificationResult
)

from app.agent.resolver import ConversationResolver

from app.services.conversation_service import (
    ConversationService,

    ConversationBusyError
)

from app.services.action_utils import IST


class FakeTMS:

    def __init__(
        self,
        api_key,
        awb
    ):

        self.api_key = api_key

        self.awb = awb

        self.requests = []

        self.processed_keys = set()

        self.reschedule_count = 0

        self.lose_first_response = True

        self.shipment = {
            "awb": awb,

            "status": "NDR",

            "payment_mode": "COD",

            "address": {
                "line1": "12 Example Street",

                "city": "Delhi",

                "pincode": "110033"
            },

            "next_attempt": None,

            "opted_out": False
        }


    async def request(
        self,
        method,
        path,
        json,
        idempotency_key
    ):

        self.requests.append(
            idempotency_key
        )

        if idempotency_key in self.processed_keys:

            return {
                "success": True
            }

        if path.endswith("/reattempt"):

            self.reschedule_count += 1

            self.shipment["next_attempt"] = {
                "date": json["date"],

                "slot": json["slot"]
            }

            self.shipment["status"] = (
                "REATTEMPT_SCHEDULED"
            )

        elif path.endswith("/opt-out"):

            self.shipment["opted_out"] = True

        else:

            raise AssertionError(
                "Unexpected test action"
            )

        self.processed_keys.add(
            idempotency_key
        )

        if self.lose_first_response:

            self.lose_first_response = False

            raise httpx.ReadTimeout(
                "Simulated lost response after write"
            )

        return {
            "success": True
        }


    async def get_shipment(self, awb):

        assert awb == self.awb

        return dict(self.shipment)


    async def check_pincode(self, pincode):

        return {
            "pincode": pincode,

            "valid": True,

            "serviceable": True
        }


async def fake_classifier(state):

    return ClassificationResult(

        decision=IntentDecision(

            intent=fallback_intent(state),

            language=state.get(
                "language",
                "en"
            )
        ),

        source="mock"
    )

@pytest_asyncio.fixture
async def test_context():

    database_url = os.getenv(
        "TEST_DATABASE_URL"
    )

    if not database_url:

        pytest.skip(
            "TEST_DATABASE_URL is not configured"
        )

    url = make_url(database_url)

    if not (
        url.database

        and url.database.endswith("_test")
    ):

        pytest.fail(
            "Integration tests require a dedicated test database"
        )

    main_url = settings.DATABASE_URL.get_secret_value()

    if main_url:

        if url.database == make_url(main_url).database:

            pytest.fail(
                "Do not run tests against the main database"
            )

    engine = create_async_engine(
        database_url,

        hide_parameters=True
    )

    session_factory = async_sessionmaker(
        engine,

        expire_on_commit=False
    )

    try:

        async with engine.begin() as connection:

            await connection.run_sync(
                Base.metadata.create_all
            )

        unique = uuid4().hex

        api_key = f"synthetic-test-key-{unique}"

        awb = f"TEST-{unique[:12]}"

        async with session_factory.begin() as session:

            tenant = Tenant(
                name="Integration Test",

                api_key_fingerprint=hashlib.sha256(
                    api_key.encode()
                ).hexdigest()
            )

            session.add(tenant)

            await session.flush()

            shipment = Shipment(

                tenant_id=tenant.id,

                awb=awb,

                brand="Test Brand",

                status="NDR",

                payment_mode="COD",

                cod_amount=399,

                customer_ref=hashlib.sha256(
                    unique.encode()
                ).hexdigest(),

                preferred_language="en",

                address={
                    "line1": "12 Example Street",

                    "city": "Delhi",

                    "pincode": "110033"
                },

                items=[],

                opted_out=False
            )

            session.add(shipment)

            await session.flush()

            ndr = NdrEvent(

                tenant_id=tenant.id,

                shipment_id=shipment.id,

                ndr_id=f"NDR-{unique[:12]}",

                reason_code="CUSTOMER_NOT_REACHABLE",

                courier_remark="Synthetic test event",

                attempt_no=1,

                attempted_at=datetime.now(
                    timezone.utc
                ),

                status="OPEN"
            )

            session.add(ndr)

            await session.flush()

            ndr_id = ndr.id

        fake_tms = FakeTMS(
            api_key=api_key,

            awb=awb
        )

        resolver = ConversationResolver(

            pincode_checker=fake_tms.check_pincode,

            graph=build_graph(
                classifier=fake_classifier
            )
        )

        service = ConversationService(

            session_factory=session_factory,

            tms_client=fake_tms,

            resolver=resolver
        )

        yield {

            "service": service,

            "session_factory": session_factory,

            "tms": fake_tms,

            "resolver": resolver,

            "ndr_id": ndr_id
        }

    finally:

        await engine.dispose()

@pytest.mark.asyncio
async def test_start_conversation(test_context):

    service = test_context["service"]

    ndr_id = test_context["ndr_id"]

    first = await service.start_for_ndr(
        ndr_id
    )

    second = await service.start_for_ndr(
        ndr_id
    )

    assert first.conversation_id == second.conversation_id

    assert len(first.messages) == 1

    assert first.messages == second.messages

    async with test_context[
        "session_factory"
    ]() as session:

        stored_messages = (
            await session.scalars(

                select(Message).where(

                    Message.conversation_id
                    == first.conversation_id
                )
            )
        ).all()

        assert len(stored_messages) == 1

@pytest.mark.asyncio
async def test_lost_response_recovery(test_context):

    service = test_context["service"]

    fake_tms = test_context["tms"]

    opening = await service.start_for_ndr(
        test_context["ndr_id"]
    )

    conversation_id = opening.conversation_id

    today = datetime.now(IST).date()

    # Select a valid future delivery date.
    delivery_date = next(

        today + timedelta(days=offset)

        for offset in range(1, 4)

        if (
            today + timedelta(days=offset)
        ).weekday() != 6
    )

    await service.receive_message(

        conversation_id,

        f"Deliver on {delivery_date.isoformat()} morning"
    )

    confirmation = await service.receive_message(

        conversation_id,

        "Yes, correct"
    )

    assert len(confirmation.messages) == 1

    assert fake_tms.reschedule_count == 1

    async with test_context[
        "session_factory"
    ]() as session:

        conversation = await session.get(
            Conversation,

            conversation_id
        )

        assert (
            conversation.status
            == "ACTION_PENDING"
        )

        action = await session.scalar(

            select(TmsAction).where(

                TmsAction.conversation_id
                == conversation_id
            )
        )

        assert action.status == "UNKNOWN"

        original_key = action.idempotency_key

    # Simulate restarting the conversation service.
    restarted_service = ConversationService(

        session_factory=test_context[
            "session_factory"
        ],

        tms_client=fake_tms,

        resolver=test_context["resolver"]
    )

    recovered = await restarted_service.resume_pending(
        conversation_id
    )

    assert len(recovered.messages) == 1

    # Two requests, but only one logical reschedule.
    assert len(fake_tms.requests) == 2

    assert fake_tms.reschedule_count == 1

    assert fake_tms.requests[0] == original_key

    assert fake_tms.requests[1] == original_key

    async with test_context[
        "session_factory"
    ]() as session:

        conversation = await session.get(
            Conversation,

            conversation_id
        )

        action = await session.scalar(

            select(TmsAction).where(

                TmsAction.conversation_id
                == conversation_id
            )
        )

        assert conversation.status == "RESOLVED"

        assert conversation.outcome == "REATTEMPT"

        assert action.status == "SUCCEEDED"

    # Duplicate confirmation after resolution.
    duplicate = await restarted_service.receive_message(

        conversation_id,

        "Yes, correct"
    )

    assert duplicate.messages == []

    assert fake_tms.reschedule_count == 1

    assert len(fake_tms.requests) == 2

@pytest.mark.asyncio
async def test_persistent_opt_out(test_context):

    service = test_context["service"]

    fake_tms = test_context["tms"]

    opening = await service.start_for_ndr(
        test_context["ndr_id"]
    )

    conversation_id = opening.conversation_id

    result = await service.receive_message(

        conversation_id,

        "STOP"
    )

    # Only one acknowledgment.
    assert len(result.messages) == 1

    async with test_context[
        "session_factory"
    ]() as session:

        conversation = await session.get(
            Conversation,

            conversation_id
        )

        ndr = await session.get(
            NdrEvent,

            test_context["ndr_id"]
        )

        opt_out = await session.scalar(

            select(OptOut).where(

                OptOut.tenant_id == ndr.tenant_id
            )
        )

        assert conversation.opted_out is True

        assert conversation.status == "OPTED_OUT"

        assert opt_out is not None

    restarted_service = ConversationService(

        session_factory=test_context[
            "session_factory"
        ],

        tms_client=fake_tms,

        resolver=test_context["resolver"]
    )

    recovered = await restarted_service.resume_pending(
        conversation_id
    )

    # Recovery must not send another acknowledgment.
    assert recovered.messages == []

    assert fake_tms.shipment["opted_out"] is True

    next_message = await restarted_service.receive_message(

        conversation_id,

        "Hello"
    )

    assert next_message.messages == []

    assert fake_tms.requests[0] == fake_tms.requests[1]

@pytest.mark.asyncio
async def test_conversation_lock(test_context):

    service = test_context["service"]

    opening = await service.start_for_ndr(
        test_context["ndr_id"]
    )

    conversation_id = opening.conversation_id

    async with service._turn_lock(
        conversation_id
    ):

        with pytest.raises(
            ConversationBusyError
        ):

            await service.receive_message(

                conversation_id,

                "Deliver tomorrow morning"
            )