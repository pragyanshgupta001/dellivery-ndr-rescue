import json
import logging

import httpx

from langchain_groq import ChatGroq

from app.core.config import settings

from app.agent.state import (
    AgentState,
    IntentDecision,
    ClassificationResult
)

from app.agent.prompts import SYSTEM_PROMPT

from app.agent.safety import (
    SIGNAL_PATTERNS,
    project_safe_utterance
)

from app.agent.language import normalize_language

from app.agent.templates import OPENING_MESSAGES

from app.core.llm_usage import (
    track_provider_request
)

logger = logging.getLogger(__name__)


class LLMUnavailableError(RuntimeError):
    pass


def build_safe_context(state: AgentState) -> dict:

    reason = state.get("reason_code")

    if reason not in OPENING_MESSAGES:
        reason = "UNKNOWN"

    pending_action = state.get("pending_action")

    if pending_action not in {
        "REATTEMPT",
        "UPDATE_ADDRESS",
        "SWITCH_TO_PREPAID",
        "CONFIRM_RTO"
    }:
        pending_action = None

    signals = [
        signal
        for signal in state.get("signals", [])
        if signal in SIGNAL_PATTERNS
    ]

    safe_text = project_safe_utterance(
        state.get("safe_utterance", "")
    )

    # Address collection must stay local.
    if (
        reason == "ADDRESS_ISSUE"
        or pending_action == "UPDATE_ADDRESS"
        or set(signals).intersection({
            "address",
            "landmark",
            "pincode"
        })
    ):
        safe_text = ""

    return {
        "safe_utterance": safe_text,

        "language": normalize_language(
            state.get("language")
        ),

        "reason_code": reason,

        "signals": signals,

        "pending_action": pending_action,

        "awaiting_confirmation": bool(
            state.get("awaiting_confirmation")
        )
    }


def build_messages(state: AgentState) -> list[dict]:

    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        },
        {
            "role": "user",
            "content": json.dumps(
                build_safe_context(state),
                ensure_ascii=False
            )
        }
    ]


async def call_gnani(
    messages: list[dict]
) -> IntentDecision:

    api_key = settings.GNANI_API_KEY.get_secret_value()

    if not api_key:
        raise LLMUnavailableError(
            "Gnani API key not configured"
        )

    url = (
        settings.GNANI_BASE_URL.rstrip("/")
        + "/chat/completions"
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": settings.GNANI_MODEL,

        "messages": messages,

        "temperature": 0,

        "max_tokens": 128,

        "stream": False,

        "reasoning_effort": "none",

        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "intent_decision",
                "schema": IntentDecision.model_json_schema()
            }
        }
    }

    with track_provider_request(
        provider="gnani",
        model=settings.GNANI_MODEL
    ) as usage:

        async with httpx.AsyncClient(
            timeout=settings.LLM_TIMEOUT_SECONDS
        ) as client:

            response = await client.post(
                url,
                headers=headers,
                json=payload
            )

            response.raise_for_status()

            data = response.json()

            usage.record_tokens(
                data.get("usage")
            )

            choice = data["choices"][0]

            if choice.get("finish_reason") != "stop":

                raise LLMUnavailableError(
                    "Incomplete Gnani response"
                )

            content = choice["message"]["content"]

            return IntentDecision.model_validate_json(
                content
            )


async def call_groq(
    messages: list[dict]
) -> IntentDecision:

    api_key = (
        settings.GROQ_API_KEY
        .get_secret_value()
    )

    if not api_key:

        raise LLMUnavailableError(
            "Groq API key not configured"
        )

    model = ChatGroq(
        model=settings.GROQ_MODEL,
        api_key=api_key,
        temperature=0,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=0
    )

    structured_model = model.with_structured_output(
        IntentDecision,
        method="function_calling",
        include_raw=True
    )

    with track_provider_request(
        provider="groq",
        model=settings.GROQ_MODEL
    ) as usage:

        result = await structured_model.ainvoke(
            messages
        )

        raw_response = result.get("raw")

        if raw_response is not None:

            token_usage = getattr(
                raw_response,
                "usage_metadata",
                None
            )

            if not token_usage:

                response_metadata = getattr(
                    raw_response,
                    "response_metadata",
                    {}
                ) or {}

                token_usage = response_metadata.get(
                    "token_usage"
                )

            usage.record_tokens(token_usage)

        if (
            result.get("parsing_error")
            is not None
            or result.get("parsed") is None
        ):

            raise LLMUnavailableError(
                "Invalid Groq structured response"
            )

        return IntentDecision.model_validate(
            result["parsed"]
        )


async def classify_intent(
    state: AgentState
) -> ClassificationResult:

    messages = build_messages(state)

    providers = {
        "gnani": call_gnani,
        "groq": call_groq
    }

    provider_order = list(dict.fromkeys([
        settings.LLM_PRIMARY_PROVIDER,
        settings.LLM_FALLBACK_PROVIDER
    ]))

    for provider_name in provider_order:

        provider = providers.get(provider_name)

        if provider is None:
            continue

        try:

            decision = await provider(messages)

            return ClassificationResult(
                decision=decision,
                source=provider_name
            )

        except Exception as exc:

            # Log only controlled metadata.
            # Never log API keys, prompts or raw
            # provider error messages.
            logger.warning(
                "LLM provider %s failed: %s",
                provider_name,
                type(exc).__name__
            )

    raise LLMUnavailableError(
        "All configured LLM providers unavailable"
    )