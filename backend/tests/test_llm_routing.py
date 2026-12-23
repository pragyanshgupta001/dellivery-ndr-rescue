import pytest

from pydantic import ValidationError

import app.agent.llm as llm

from app.core.config import settings

from app.agent.graph import (
    build_graph,
    prepare_state
)

from app.agent.state import IntentDecision

from app.agent.safety import project_safe_utterance


@pytest.fixture(autouse=True)
def provider_order(monkeypatch):

    monkeypatch.setattr(
        settings,
        "LLM_PRIMARY_PROVIDER",
        "gnani"
    )

    monkeypatch.setattr(
        settings,
        "LLM_FALLBACK_PROVIDER",
        "groq"
    )


def test_safe_utterance_masks_private_data():

    result = project_safe_utterance(
        "Rahul 9876543210 deliver tomorrow morning"
    )

    assert "rahul" not in result

    assert "9876543210" not in result

    assert "tomorrow" in result

    assert "morning" in result


def test_model_cannot_confirm_action():

    with pytest.raises(ValidationError):

        IntentDecision(
            intent="CONFIRM",
            language="en"
        )


@pytest.mark.asyncio
async def test_local_rules_bypass_llm():

    async def unexpected_classifier(state):

        pytest.fail(
            "LLM should not run"
        )

    graph = build_graph(
        classifier=unexpected_classifier
    )

    state = prepare_state(
        message="Deliver tomorrow morning",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "REATTEMPT"

    assert result["classification_source"] == "local"


@pytest.mark.asyncio
async def test_gnani_primary(monkeypatch):

    calls = []

    async def fake_gnani(messages):

        calls.append("gnani")

        return IntentDecision(
            intent="REATTEMPT",
            language="hinglish"
        )

    async def fake_groq(messages):

        pytest.fail(
            "Groq should not run"
        )

    monkeypatch.setattr(
        llm,
        "call_gnani",
        fake_gnani
    )

    monkeypatch.setattr(
        llm,
        "call_groq",
        fake_groq
    )

    graph = build_graph()

    state = prepare_state(
        message="Kal nahi parso shaam ko bhejdo",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["classification_source"] == "gnani"

    assert calls == ["gnani"]


@pytest.mark.asyncio
async def test_groq_fallback(monkeypatch):

    calls = []

    async def failed_gnani(messages):

        calls.append("gnani")

        raise TimeoutError()

    async def successful_groq(messages):

        calls.append("groq")

        return IntentDecision(
            intent="REATTEMPT",
            language="hinglish"
        )

    monkeypatch.setattr(
        llm,
        "call_gnani",
        failed_gnani
    )

    monkeypatch.setattr(
        llm,
        "call_groq",
        successful_groq
    )

    graph = build_graph()

    state = prepare_state(
        message="Kal nahi parso shaam ko bhejdo",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "REATTEMPT"

    assert result["classification_source"] == "groq"

    assert calls == ["gnani", "groq"]


@pytest.mark.asyncio
async def test_both_providers_fail(monkeypatch):

    async def unavailable(messages):

        raise TimeoutError()

    monkeypatch.setattr(
        llm,
        "call_gnani",
        unavailable
    )

    monkeypatch.setattr(
        llm,
        "call_groq",
        unavailable
    )

    graph = build_graph()

    state = prepare_state(
        message="Please deliver tomorrow morning",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "REATTEMPT"

    assert result["classification_source"] == "fallback"


@pytest.mark.asyncio
async def test_stop_bypasses_both_providers():

    async def unexpected_classifier(state):

        pytest.fail(
            "STOP must not reach an LLM"
        )

    graph = build_graph(
        classifier=unexpected_classifier
    )

    state = prepare_state(
        message="STOP",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    result = await graph.ainvoke(state)

    assert result["intent"] == "OPT_OUT"

    assert result["classification_source"] == "safety_guard"


def test_address_is_not_sent_to_provider():

    state = prepare_state(
        message="My address is House 24, Gandhi Nagar",
        reason_code="ADDRESS_ISSUE"
    )

    context = llm.build_safe_context(state)

    assert context["safe_utterance"] == ""

    assert "Gandhi Nagar" not in str(context)


def test_no_phone_in_provider_payload():

    state = prepare_state(
        message="Call 9876543210 and deliver tomorrow",
        reason_code="CUSTOMER_NOT_REACHABLE"
    )

    messages = llm.build_messages(state)

    assert "9876543210" not in str(messages)