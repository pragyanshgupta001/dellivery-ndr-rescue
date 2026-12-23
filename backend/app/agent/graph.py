from langgraph.graph import StateGraph, START, END

from app.agent.state import (
    AgentState,
    ModelIntent
)

from app.agent.language import detect_language

from app.agent.safety import (
    detect_safety_intent,
    extract_safe_signals,
    project_safe_utterance
)

from app.agent.local_rules import detect_local_intent

from app.agent.llm import (
    classify_intent,
    build_safe_context
)

from app.agent.templates import OPENING_MESSAGES


def prepare_state(
    message: str,
    reason_code: str,
    previous_language: str | None = None,
    awaiting_confirmation: bool = False,
    pending_action: str | None = None
) -> AgentState:

    if reason_code not in OPENING_MESSAGES:
        reason_code = "UNKNOWN"

    allowed_actions = {
        "REATTEMPT",
        "UPDATE_ADDRESS",
        "SWITCH_TO_PREPAID",
        "CONFIRM_RTO"
    }

    if pending_action not in allowed_actions:
        pending_action = None

    awaiting_confirmation = (
        awaiting_confirmation
        and pending_action is not None
    )

    signals = extract_safe_signals(message)

    safe_utterance = project_safe_utterance(message)

    if (
        reason_code == "ADDRESS_ISSUE"
        or pending_action == "UPDATE_ADDRESS"
        or set(signals).intersection({
            "address",
            "landmark",
            "pincode"
        })
    ):
        safe_utterance = ""

    return {
        "language": detect_language(
            message,
            previous_language
        ),

        "reason_code": reason_code,

        "awaiting_confirmation": awaiting_confirmation,

        "pending_action": pending_action,

        "signals": signals,

        "safe_utterance": safe_utterance,

        "safety_intent": detect_safety_intent(
            message,
            awaiting_confirmation
        ),

        "local_intent": detect_local_intent(
            message
        )
    }


def safety_node(state: AgentState) -> dict:

    if state.get("safety_intent"):

        return {
            "intent": state["safety_intent"],
            "classification_source": "safety_guard"
        }

    return {}


def route_after_safety(state: AgentState) -> str:

    if state.get("safety_intent"):
        return "finish"

    return "local"


def local_node(state: AgentState) -> dict:

    if state.get("local_intent"):

        return {
            "intent": state["local_intent"],
            "classification_source": "local"
        }

    return {}


def route_after_local(state: AgentState) -> str:

    if state.get("local_intent"):
        return "finish"

    return "classify"


def fallback_intent(state: AgentState) -> ModelIntent:

    signals = set(state.get("signals", []))

    if not signals:
        return "UNKNOWN"

    if "negation" in signals:
        return "UNKNOWN"

    candidates = set()

    if "refuse" in signals:
        candidates.add("REFUSAL")

    if "prepaid" in signals:
        candidates.add("SWITCH_TO_PREPAID")

    if signals.intersection({
        "address",
        "landmark",
        "pincode"
    }):
        candidates.add("UPDATE_ADDRESS")

    if signals.intersection({
        "reschedule",
        "tomorrow",
        "day_after_tomorrow",
        "morning",
        "afternoon",
        "evening"
    }):
        candidates.add("REATTEMPT")

    if len(candidates) == 1:
        return candidates.pop()

    if candidates:
        return "UNKNOWN"

    if "off_topic" in signals:
        return "OFF_TOPIC"

    return "UNKNOWN"


def build_graph(classifier=classify_intent):

    async def classify_node(state: AgentState) -> dict:

        safe_context = build_safe_context(state)

        if not (
            safe_context["signals"]
            or safe_context["safe_utterance"]
        ):
            return {
                "intent": "UNKNOWN",
                "classification_source": "local"
            }

        try:

            result = await classifier(state)

            return {
                "intent": result.decision.intent,

                "language": result.decision.language,

                "model_day": result.decision.delivery_day,

                "model_slot": result.decision.delivery_slot,

                "classification_source": result.source
            }

        except Exception:

            return {
                "intent": fallback_intent(state),

                "classification_source": "fallback"
            }

    workflow = StateGraph(AgentState)

    workflow.add_node(
        "safety",
        safety_node
    )

    workflow.add_node(
        "local",
        local_node
    )

    workflow.add_node(
        "classify",
        classify_node
    )

    workflow.add_edge(
        START,
        "safety"
    )

    workflow.add_conditional_edges(
        "safety",
        route_after_safety,
        {
            "finish": END,
            "local": "local"
        }
    )

    workflow.add_conditional_edges(
        "local",
        route_after_local,
        {
            "finish": END,
            "classify": "classify"
        }
    )

    workflow.add_edge(
        "classify",
        END
    )

    return workflow.compile()


agent_graph = build_graph()