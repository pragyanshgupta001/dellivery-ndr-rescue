from datetime import date

import pytest

from app.agent.graph import (
    build_graph,
    fallback_intent
)

from app.agent.state import (
    IntentDecision,
    ClassificationResult
)

from app.agent.resolver import (
    ConversationResolver,
    start_conversation
)

from app.schemas.actions import ActionType


TODAY = date(2026, 12, 24)


async def fake_classifier(state):

    signals = set(
        state.get("signals", [])
    )

    day = "unknown"

    for value in [
        "day_after_tomorrow",
        "tomorrow",
        "today"
    ]:

        if value in signals:

            day = value

            break

    slot = "unknown"

    for value in [
        "morning",
        "afternoon",
        "evening"
    ]:

        if value in signals:

            slot = value

            break

    return ClassificationResult(
        decision=IntentDecision(
            intent=fallback_intent(state),

            language=state.get(
                "language", "en"
            ),

            delivery_day=day,

            delivery_slot=slot
        ),

        source="mock"
    )


async def fake_pincode_checker(pincode):

    return {
        "valid": True,

        "serviceable": (
            pincode != "202001"
        )
    }


@pytest.fixture
def resolver():

    return ConversationResolver(
        pincode_checker=fake_pincode_checker,

        graph=build_graph(
            classifier=fake_classifier
        )
    )


def initial_state(
    reason="CUSTOMER_NOT_REACHABLE"
):

    return start_conversation(
        reason_code=reason,

        language="en",

        payment_mode="COD",

        address={
            "line1": "12 Example Street",

            "city": "Delhi",

            "pincode": "110033"
        }
    ).state

@pytest.mark.asyncio
async def test_multiturn_reschedule(resolver):

    state = initial_state()

    result = await resolver.handle_turn(
        state,
        "Tomorrow",
        today=TODAY
    )

    assert result.state.stage == "COLLECTING"

    assert result.state.draft["date"] == "2026-12-25"

    assert result.state.expected_field == "slot"

    assert result.ready_action is None

    result = await resolver.handle_turn(
        result.state,
        "Morning",
        today=TODAY
    )

    assert (
        result.state.stage
        == "AWAITING_CONFIRMATION"
    )

    assert result.state.proposal.version == 1

    assert (
        result.state.proposal.payload["slot"]
        == "morning"
    )

    assert result.ready_action is None

@pytest.mark.asyncio
async def test_explicit_confirmation(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Deliver tomorrow morning",

        today=TODAY
    )

    result = await resolver.handle_turn(
        result.state,

        "Yes, correct",

        today=TODAY
    )

    assert result.state.stage == "CONFIRMED"

    assert result.ready_action is not None

    assert (
        result.ready_action.action_type
        == ActionType.REATTEMPT
    )

@pytest.mark.asyncio
async def test_customer_changes_slot(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Deliver tomorrow morning",

        today=TODAY
    )

    assert result.state.proposal.version == 1

    result = await resolver.handle_turn(
        result.state,

        "Evening instead",

        today=TODAY
    )

    assert (
        result.state.stage
        == "AWAITING_CONFIRMATION"
    )

    assert result.state.proposal.version == 2

    assert (
        result.state.proposal.payload["slot"]
        == "evening"
    )

    assert result.ready_action is None

@pytest.mark.asyncio
async def test_duplicate_confirmation(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Deliver tomorrow morning",

        today=TODAY
    )

    first = await resolver.handle_turn(
        result.state,

        "Yes",

        today=TODAY
    )

    second = await resolver.handle_turn(
        first.state,

        "Yes",

        today=TODAY
    )

    assert (
        first.ready_action.version
        == second.ready_action.version
    )

    assert (
        first.ready_action.payload
        == second.ready_action.payload
    )

@pytest.mark.asyncio
async def test_invalid_sunday_delivery(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Tomorrow morning",

        today=date(2026, 12, 26)
    )

    assert result.state.stage == "COLLECTING"

    assert result.state.expected_field == "date"

    assert result.ready_action is None

@pytest.mark.asyncio
async def test_pincode_correction(resolver):

    state = initial_state(
        "ADDRESS_ISSUE"
    )

    result = await resolver.handle_turn(
        state,

        "My correct address is House 14, "
        "Gandhi Nagar, pincode 12345",

        today=TODAY
    )

    assert (
        result.state.expected_field
        == "pincode"
    )

    assert (
        result.state.draft["line1"]
        == "House 14, Gandhi Nagar"
    )

    assert result.ready_action is None

    result = await resolver.handle_turn(
        result.state,

        "110033",

        today=TODAY
    )

    assert (
        result.state.stage
        == "AWAITING_CONFIRMATION"
    )

    assert (
        result.state.proposal.payload["pincode"]
        == "110033"
    )

    assert (
        result.state.proposal.payload["city"]
        == "Delhi"
    )

@pytest.mark.asyncio
async def test_prepaid_conversion(resolver):

    result = await resolver.handle_turn(
        initial_state("COD_NOT_READY"),

        "Pay online",

        today=TODAY
    )

    assert (
        result.state.stage
        == "AWAITING_CONFIRMATION"
    )

    result = await resolver.handle_turn(
        result.state,

        "Yes",

        today=TODAY
    )

    assert (
        result.ready_action.action_type
        == ActionType.SWITCH_TO_PREPAID
    )

    assert (
        result.ready_action.payload["mode"]
        == "prepaid"
    )

@pytest.mark.asyncio
async def test_customer_refusal(resolver):

    result = await resolver.handle_turn(
        initial_state("CUSTOMER_REFUSED"),

        "I don't want this order",

        today=TODAY
    )

    assert (
        result.state.stage
        == "AWAITING_CONFIRMATION"
    )

    assert result.ready_action is None

    result = await resolver.handle_turn(
        result.state,

        "Yes, correct",

        today=TODAY
    )

    assert (
        result.ready_action.action_type
        == ActionType.CONFIRM_RTO
    )

@pytest.mark.asyncio
async def test_stop_opt_out(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "STOP",

        today=TODAY
    )

    assert result.state.stage == "OPTED_OUT"

    assert (
        result.ready_action.action_type
        == ActionType.OPT_OUT
    )

    next_result = await resolver.handle_turn(
        result.state,

        "Hello",

        today=TODAY
    )

    assert next_result.messages == []

    assert next_result.ready_action is None

@pytest.mark.asyncio
async def test_abuse_does_not_create_rto(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Stop wasting my time",

        today=TODAY
    )

    assert result.state.stage == "CLOSED"

    assert result.ready_action is None

@pytest.mark.asyncio
async def test_no_proposal_no_confirmation(
    resolver
):

    result = await resolver.handle_turn(
        initial_state(),

        "Yes",

        today=TODAY
    )

    assert result.ready_action is None

    assert result.state.stage != "CONFIRMED"

@pytest.mark.asyncio
async def test_ambiguous_date(resolver):

    result = await resolver.handle_turn(
        initial_state(),

        "Tomorrow or day after tomorrow",

        today=TODAY
    )

    assert result.state.expected_field == "date"

    assert result.state.proposal is None

    assert result.ready_action is None