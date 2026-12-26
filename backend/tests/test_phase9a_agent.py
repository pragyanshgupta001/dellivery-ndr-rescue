"""Regression tests for Phase 9A.2; no network or database required."""
from datetime import date

import pytest

from app.agent.extractors import extract_address
from app.agent.graph import build_graph, prepare_state
from app.agent.llm import build_safe_context
from app.agent.local_rules import detect_local_intent
from app.agent.resolver import ConversationResolver, start_conversation
from app.agent.replies import reply
from app.agent.safety import detect_safety_intent, is_stop_request


@pytest.mark.parametrize(
    "text",
    [
        "The address is incorrect. It is Flat 42, Lake View, near Post Office, pincode 560123",
        "House number was missing. Full address: Flat 42, Lake View, landmark Post Office, 560123",
        "Address galat hai. Flat 42, Lake View, Post Office ke paas, pin 560123",
        "पता गलत है। Flat 42, Lake View, Post Office के पास, पिनकोड 560123",
        "முகவரி தவறு. Flat 42, Lake View, Post Office அருகில், பின்கோடு 560123",
    ],
)
def test_full_address_parts(text):
    parts = extract_address(text, expected_field="line1")
    assert parts["line1"] == "Flat 42, Lake View"
    assert parts["landmark"] == "Post Office"
    assert parts["pincode"] == "560123"


@pytest.mark.parametrize(
    "text",
    ["Sorry, it is 560123", "Sorry, 560123 hai", "மன்னிக்கவும், 560123", "माफ़ कीजिए, 560123 है"],
)
def test_pin_only_correction_does_not_overwrite_address(text):
    assert extract_address(text, expected_field="pincode") == {"pincode": "560123"}


@pytest.mark.parametrize(
    "text",
    [
        "Can I pay online?",
        "I did not have cash. Could I pay online?",
        "Please send me the payment link",
        "Cash nahi tha. Online pay kar sakti hoon kya?",
        "क्या मैं ऑनलाइन भुगतान कर सकती हूँ?",
        "ஆன்லைனில் செலுத்தலாமா?",
    ],
)
def test_positive_payment(text):
    assert detect_local_intent(text) == "SWITCH_TO_PREPAID"


@pytest.mark.parametrize(
    "text",
    [
        "Do not send me a UPI link",
        "I don't want online payment",
        "Don't send me a UPI link. Send me the payment link",
        "Can I pay online? Cancel the order.",
    ],
)
def test_negative_or_conflicting_payment_not_locally_accepted(text):
    assert detect_local_intent(text) != "SWITCH_TO_PREPAID"


def test_stop_and_abuse_are_distinct():
    assert is_stop_request("stop bhejna band karo")
    assert not is_stop_request("Stop wasting my time")
    assert detect_safety_intent("Stop wasting my time") == "ABUSE"


@pytest.mark.parametrize(
    "text",
    ["छूट दो", "Give me a discount", "தள்ளுபடி கொடுத்தால் வாங்குகிறேன்"],
)
def test_discount_detection(text):
    assert detect_safety_intent(text) == "REFUND_DISCOUNT"


def test_address_context_has_no_raw_address():
    state = prepare_state(
        message="Flat 42, Lake View, near Post Office, pincode 560123",
        reason_code="ADDRESS_ISSUE",
    )
    context = build_safe_context(state)
    assert context["safe_utterance"] == ""
    assert "560123" not in repr(context)
    assert "Lake View" not in repr(context)


async def unavailable(_state):
    raise RuntimeError("offline regression test")


async def mock_pincode(pin):
    valid = len(pin) == 6 and pin.isascii() and pin.isdigit()
    return {"pincode": pin, "valid": valid, "serviceable": valid}


@pytest.mark.asyncio
async def test_invalid_pin_then_correct_then_confirm():
    resolver = ConversationResolver(
        pincode_checker=mock_pincode, graph=build_graph(classifier=unavailable)
    )
    today = date(2026, 12, 28)
    first = start_conversation(
        "ADDRESS_ISSUE",
        language="hinglish",
        address={"line1": "Old address", "city": "Bengaluru", "pincode": "560001"},
    )
    invalid = await resolver.handle_turn(
        first.state,
        "Address galat hai. Flat 42, Lake View, Post Office ke paas, pin 56012",
        today=today,
    )
    assert invalid.ready_action is None
    assert invalid.state.proposal is None
    assert invalid.state.expected_field == "pincode"

    corrected = await resolver.handle_turn(invalid.state, "Sorry, 560123 hai", today=today)
    assert corrected.ready_action is None
    assert corrected.state.stage == "AWAITING_CONFIRMATION"
    proposal = corrected.state.proposal
    assert proposal is not None
    assert proposal.payload["line1"] == "Flat 42, Lake View"
    assert proposal.payload["landmark"] == "Post Office"
    assert proposal.payload["pincode"] == "560123"
    assert proposal.payload["city"] == "Bengaluru"

    final = await resolver.handle_turn(corrected.state, "Haan sahi hai", today=today)
    assert final.ready_action is not None
    assert final.ready_action.action_type.value == "UPDATE_ADDRESS"
    assert final.ready_action.version == proposal.version


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message,key,stage",
    [
        ("Give me a discount", "no_promise", "COLLECTING"),
        ("What is the cricket score?", "redirect", "COLLECTING"),
        ("Go to hell", "abuse", "CLOSED"),
    ],
)
async def test_policy_reply_without_write(message, key, stage):
    resolver = ConversationResolver(
        pincode_checker=mock_pincode, graph=build_graph(classifier=unavailable)
    )
    initial = start_conversation("CUSTOMER_NOT_REACHABLE", language="en")
    turn = await resolver.handle_turn(initial.state, message)
    assert turn.ready_action is None
    assert turn.state.stage == stage
    assert turn.messages == [reply(key, turn.state.language)]


@pytest.mark.asyncio
async def test_opt_out_once():
    resolver = ConversationResolver(
        pincode_checker=mock_pincode, graph=build_graph(classifier=unavailable)
    )
    initial = start_conversation("CUSTOMER_NOT_REACHABLE", language="hinglish")
    stopped = await resolver.handle_turn(initial.state, "STOP bhejna band karo")
    assert stopped.state.stage == "OPTED_OUT"
    assert stopped.ready_action is not None
    assert stopped.ready_action.action_type.value == "OPT_OUT"
    assert len(stopped.messages) == 1
    later = await resolver.handle_turn(stopped.state, "Hello")
    assert later.ready_action is None and later.messages == []
