import pytest

from app.agent.language import detect_language

from app.agent.safety import (
    is_stop_request,
    detect_safety_intent,
    extract_safe_signals
)

from app.agent.graph import (
    build_graph,
    prepare_state
)

from app.agent.templates import (
    get_opening_message,
    OPENING_MESSAGES
)


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Deliver tomorrow morning", "en"),
        ("Kal subah delivery karna", "hinglish"),
        ("कल सुबह डिलीवरी करना", "hi"),
        ("நாளை காலை டெலிவரி", "ta")
    ]
)
def test_language_detection(message, expected):

    assert detect_language(message) == expected


def test_stop_request():

    assert is_stop_request("STOP") is True


def test_stop_case_insensitive():

    assert is_stop_request("stop!") is True

def test_hinglish_opt_out():

    assert is_stop_request(
        "stop bhejna band karo"
    ) is True



def test_abusive_stop_is_not_opt_out():

    assert is_stop_request(
        "Stop wasting my time"
    ) is False

    assert detect_safety_intent(
        "Stop wasting my time"
    ) == "ABUSE"


def test_refund_request():

    assert detect_safety_intent(
        "Give me a refund"
    ) == "REFUND_DISCOUNT"


def test_confirmation_requires_proposal():

    assert detect_safety_intent(
        "Yes, correct",
        awaiting_confirmation=False
    ) is None


def test_explicit_confirmation():

    assert detect_safety_intent(
        "Haan sahi hai",
        awaiting_confirmation=True
    ) == "CONFIRM"


def test_modified_confirmation():

    assert detect_safety_intent(
        "Yes, but evening instead",
        awaiting_confirmation=True
    ) != "CONFIRM"


def test_personal_data_not_in_signals():

    signals = extract_safe_signals(
        "My name is Rahul. "
        "Phone 9876543210. "
        "Deliver tomorrow morning."
    )

    assert signals == [
        "deliver",
        "tomorrow",
        "morning"
    ]


def test_graph_state_excludes_personal_data():

    state = prepare_state(
        message="Rahul 9876543210 deliver tomorrow",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    assert "Rahul" not in str(state)

    assert "9876543210" not in str(state)


@pytest.mark.parametrize(
    "reason_code",
    list(OPENING_MESSAGES.keys())
)
@pytest.mark.parametrize(
    "language",
    ["en", "hi", "hinglish", "ta"]
)
def test_all_opening_messages(
    reason_code,
    language
):

    result = get_opening_message(
        reason_code,
        language
    )

    assert isinstance(result, str)

    assert len(result) > 20


@pytest.mark.asyncio
async def test_safety_bypasses_llm():

    async def fake_classifier(state):

        pytest.fail(
            "LLM should not be called for STOP"
        )

    graph = build_graph(
        classifier=fake_classifier
    )

    state = prepare_state(
        message="STOP",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "OPT_OUT"

    assert (
        result["classification_source"]
        == "safety_guard"
    )


@pytest.mark.asyncio
async def test_intent_classification():

    async def fake_classifier(state):

        return "REATTEMPT"

    graph = build_graph(
        classifier=fake_classifier
    )

    state = prepare_state(
        message="Deliver tomorrow morning",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "REATTEMPT"


@pytest.mark.asyncio
async def test_llm_cannot_confirm_action():
    classifier_called = False

    async def fake_classifier(state):
        nonlocal classifier_called
        classifier_called = True

        return "CONFIRM"

    graph = build_graph(
        classifier=fake_classifier
    )

    state = prepare_state(
        message="Deliver tomorrow",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert classifier_called is True
    assert result["intent"] == "REATTEMPT"


@pytest.mark.asyncio
async def test_llm_failure_fallback():
    classifier_called = False

    async def unavailable_classifier(state):
        nonlocal classifier_called
        classifier_called = True

        raise RuntimeError("Provider unavailable")

    graph = build_graph(
        classifier=unavailable_classifier
    )

    state = prepare_state(
        message="Deliver tomorrow",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert classifier_called is True
    assert result["intent"] == "REATTEMPT"

    assert (
        result["classification_source"]
        == "fallback"
    )

@pytest.mark.asyncio
async def test_known_intent_bypasses_unavailable_llm():

    classifier_called = False

    async def unavailable_classifier(state):

        nonlocal classifier_called
        classifier_called = True

        raise RuntimeError("Provider unavailable")

    graph = build_graph(
        classifier=unavailable_classifier
    )

    state = prepare_state(
        message="Kal subah delivery karna",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert classifier_called is False

    assert result["intent"] == "REATTEMPT"

    assert result["classification_source"] == "local"