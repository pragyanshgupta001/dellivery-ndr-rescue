from datetime import date, datetime

from collections.abc import Awaitable, Callable

from pydantic import ValidationError

from app.agent.graph import (
    agent_graph,
    prepare_state
)

from app.agent.language import (
    normalize_language,
    detect_language
)

from app.agent.safety import (
    detect_safety_intent,
    is_confirmation,
    is_rejection
)

from app.agent.templates import get_opening_message

from app.agent.extractors import (
    extract_schedule,
    extract_address
)

from app.agent.replies import (
    reply,
    localized_slot
)

from app.agent.conversation_state import (
    ConversationState,
    ActionProposal,
    TurnResult
)

from app.schemas.actions import ActionType

from app.services.action_utils import (
    IST,
    ActionValidationError,
    validate_payload,
    validate_delivery_date
)


PincodeChecker = Callable[
    [str],
    Awaitable[dict]
]


INTENT_ACTIONS = {
    "REATTEMPT": ActionType.REATTEMPT,

    "UPDATE_ADDRESS": ActionType.UPDATE_ADDRESS,

    "SWITCH_TO_PREPAID": ActionType.SWITCH_TO_PREPAID,

    "REFUSAL": ActionType.CONFIRM_RTO
}


class ConversationResolver:

    def __init__(
        self,
        pincode_checker: PincodeChecker,
        graph=agent_graph
    ):

        self.pincode_checker = pincode_checker

        self.graph = graph


    async def handle_turn(
        self,
        previous_state: ConversationState,
        message: str,
        today: date | None = None
    ) -> TurnResult:

        # Do not mutate the caller's previous state.
        state = previous_state.model_copy(
            deep=True
        )

        today = today or datetime.now(IST).date()

        message = message.strip()

        if not message:

            return TurnResult(state=state)

        # Already opted out: no more replies.
        if state.stage == "OPTED_OUT":

            return TurnResult(state=state)

        state.language = detect_language(
            message,
            state.language
        )

        awaiting = (
            state.stage == "AWAITING_CONFIRMATION"
            and state.proposal is not None
        )

        safety = detect_safety_intent(
            message,

            awaiting_confirmation=awaiting
        )

        # STOP takes priority, even if another
        # action is confirmed or a chat is closed.
        if safety == "OPT_OUT":

            state.classification_source = "safety_guard"

            return self._opt_out(state)

        if state.stage == "CONFIRMED":

            # Duplicate confirmation must reuse
            # the same proposal and version.
            return TurnResult(
                state=state,

                ready_action=(
                    state.proposal
                    if is_confirmation(message)
                    else None
                )
            )

        if state.stage in {"CLOSED", "HANDOFF"}:

            return TurnResult(state=state)

        if safety == "ABUSE":

            state.proposal = None

            state.draft = {}

            state.active_action = None

            state.stage = "CLOSED"

            return respond(
                state,
                "abuse"
            )

        if safety == "REFUND_DISCOUNT":

            invalidate_proposal(state)

            return respond(
                state,
                "no_promise"
            )

        if safety == "CONFIRM":

            return self._confirm(
                state,
                today
            )

        was_awaiting = awaiting

        previous_action = state.active_action

        if was_awaiting:

            # A changed or unclear response must
            # never confirm the old proposal.
            invalidate_proposal(state)

            if is_rejection(message):

                state.draft = {}

                return respond(
                    state,
                    "ask_change"
                )

        # Interpret yes/no in the original
        # CUSTOMER_REFUSED opening message,
        # not as confirmation of an action.
        if (
            state.reason_code == "CUSTOMER_REFUSED"
            and state.active_action is None
            and is_rejection(message)
        ):

            intent = "REFUSAL"

            understanding = {}

        elif (
            state.reason_code == "CUSTOMER_REFUSED"
            and state.active_action is None
            and is_confirmation(message)
        ):

            intent = "REATTEMPT"

            understanding = {}

        else:

            graph_state = prepare_state(
                message=message,

                reason_code=state.reason_code,

                previous_language=state.language,

                awaiting_confirmation=False,

                pending_action=(
                    state.active_action.value
                    if state.active_action
                    else None
                )
            )

            understanding = await self.graph.ainvoke(
                graph_state
            )

            intent = understanding["intent"]

            state.language = understanding["language"]

            state.classification_source = understanding.get(
                "classification_source"
            )

        if intent == "OFF_TOPIC":

            return respond(
                state,
                "redirect"
            )

        requested_action = INTENT_ACTIONS.get(
            intent
        )

        # If intent is unclear, continue collecting
        # fields for the active conversation task.
        action_type = (
            requested_action
            or state.active_action
        )

        if action_type is None:

            return respond(
                state,
                "redirect"
            )

        same_action = (
            action_type == previous_action
        )

        if not same_action:

            state.draft = {}

            state.expected_field = None

        state.active_action = action_type

        try:

            if action_type == ActionType.REATTEMPT:

                return self._collect_reattempt(
                    state,

                    message,

                    understanding,

                    today,

                    was_awaiting and same_action
                )

            if action_type == ActionType.UPDATE_ADDRESS:

                return await self._collect_address(
                    state,

                    message,

                    was_awaiting and same_action
                )

            if action_type == ActionType.SWITCH_TO_PREPAID:

                if was_awaiting and same_action:

                    if intent in {
                        "CHANGE",
                        "UNKNOWN"
                    }:

                        return respond(
                            state,
                            "ask_change"
                        )

                return self._collect_prepaid(state)

            if action_type == ActionType.CONFIRM_RTO:

                if (
                    was_awaiting
                    and same_action
                    and intent in {"CHANGE", "UNKNOWN"}
                ):

                    return respond(
                        state,
                        "ask_change"
                    )

                return create_proposal(
                    state,

                    ActionType.CONFIRM_RTO,

                    {
                        "reason": "customer_refused"
                    }
                )

        except (ValidationError, ActionValidationError):

            # Validation errors must not cause a
            # shipment update or expose raw PII.
            state.stage = "HANDOFF"

            state.proposal = None

            return respond(
                state,
                "handoff"
            )

        return respond(
            state,
            "redirect"
        )

    def _collect_reattempt(
        self,
        state: ConversationState,
        message: str,
        understanding: dict,
        today: date,
        editing: bool = False
    ) -> TurnResult:

        changes = extract_schedule(
            message=message,

            today=today,

            model_day=understanding.get(
                "model_day"
            ),

            model_slot=understanding.get(
                "model_slot"
            )
        )

        if editing and not changes:

            return respond(
                state,
                "ask_change"
            )

        state.draft.update(changes)

        delivery_date = state.draft.get(
            "date"
        )

        slot = state.draft.get(
            "slot"
        )

        if not delivery_date:

            state.expected_field = "date"

            return respond(
                state,
                "ask_date"
            )

        try:

            validate_delivery_date(
                delivery_date,

                today=today
            )

        except ActionValidationError:

            state.draft.pop(
                "date",
                None
            )

            state.expected_field = "date"

            return respond(
                state,
                "invalid_date"
            )

        if not slot:

            state.expected_field = "slot"

            return respond(
                state,
                "ask_slot"
            )

        return create_proposal(
            state,

            ActionType.REATTEMPT,

            {
                "date": delivery_date,

                "slot": slot
            }
        )

    async def _collect_address(
        self,
        state: ConversationState,
        message: str,
        editing: bool = False
    ) -> TurnResult:

        changes = extract_address(
            message,

            expected_field=state.expected_field
        )

        if editing and not changes:

            return respond(
                state,
                "ask_change"
            )

        # If the customer only provides a new
        # landmark, retain the existing address.
        if (
            changes.get("landmark")
            and not changes.get("line1")
            and not state.draft
        ):

            state.draft.update({
                "line1": state.current_address.get(
                    "line1"
                ),

                "city": state.current_address.get(
                    "city"
                ),

                "pincode": state.current_address.get(
                    "pincode"
                )
            })

        state.draft.update(changes)

        line1 = state.draft.get("line1")

        city = (
            state.draft.get("city")
            or state.current_address.get("city")
        )

        pincode = state.draft.get("pincode")

        landmark = state.draft.get("landmark")

        if not line1:

            state.expected_field = "line1"

            return respond(
                state,
                "ask_address"
            )

        if not city:

            state.expected_field = "city"

            return respond(
                state,
                "ask_city"
            )

        state.draft["city"] = city

        if not pincode:

            state.expected_field = "pincode"

            return respond(
                state,
                "ask_pincode"
            )

        if not (
            isinstance(pincode, str)
            and len(pincode) == 6
            and pincode.isascii()
            and pincode.isdigit()
        ):

            state.draft.pop(
                "pincode",
                None
            )

            state.expected_field = "pincode"

            return respond(
                state,
                "invalid_pincode"
            )

        try:

            result = await self.pincode_checker(
                pincode
            )

            valid = result.get("valid") is True

            serviceable = (
                result.get("serviceable") is True
            )

        except Exception:

            state.stage = "HANDOFF"

            return respond(
                state,
                "handoff"
            )

        if not valid or not serviceable:

            state.draft.pop(
                "pincode",
                None
            )

            state.expected_field = "pincode"

            return respond(
                state,
                "invalid_pincode"
            )

        return create_proposal(
            state,

            ActionType.UPDATE_ADDRESS,

            {
                "line1": line1,

                "city": city,

                "pincode": pincode,

                "landmark": landmark
            }
        )

    def _collect_prepaid(
        self,
        state: ConversationState
    ) -> TurnResult:

        if state.payment_mode.upper() != "COD":

            state.active_action = ActionType.REATTEMPT

            state.draft = {}

            state.expected_field = "date"

            return respond(
                state,
                "already_prepaid"
            )

        return create_proposal(
            state,

            ActionType.SWITCH_TO_PREPAID,

            {
                "mode": "prepaid"
            }
        )

    def _confirm(
        self,
        state: ConversationState,
        today: date
    ) -> TurnResult:

        if (
            state.stage != "AWAITING_CONFIRMATION"
            or state.proposal is None
        ):

            return respond(
                state,
                "redirect"
            )

        proposal = state.proposal

        if (
            proposal.action_type
            == ActionType.REATTEMPT
        ):

            try:

                validate_delivery_date(
                    proposal.payload["date"],

                    today=today
                )

            except ActionValidationError:

                invalidate_proposal(state)

                state.draft.pop(
                    "date",
                    None
                )

                state.expected_field = "date"

                return respond(
                    state,
                    "invalid_date"
                )

        state.stage = "CONFIRMED"

        state.classification_source = "safety_guard"

        return TurnResult(
            state=state,

            messages=[
                reply(
                    "request_ready",
                    state.language
                )
            ],

            ready_action=proposal
        )

    def _opt_out(
        self,
        state: ConversationState
    ) -> TurnResult:

        state.proposal_version += 1

        state.execution_notice_sent = False

        state.execution_completed = False

        state.draft = {}

        state.active_action = ActionType.OPT_OUT

        state.proposal = ActionProposal(
            version=state.proposal_version,

            action_type=ActionType.OPT_OUT,

            payload={}
        )

        state.stage = "OPTED_OUT"

        state.expected_field = None

        return TurnResult(
            state=state,

            messages=[
                reply(
                    "opt_out",
                    state.language
                )
            ],

            ready_action=state.proposal
        )

def start_conversation(
    reason_code: str,
    language: str | None = None,
    payment_mode: str = "COD",
    address: dict | None = None
) -> TurnResult:

    state = ConversationState(
        reason_code=reason_code,

        language=normalize_language(language),

        payment_mode=payment_mode,

        current_address=dict(address or {})
    )

    if reason_code == "ADDRESS_ISSUE":

        state.active_action = ActionType.UPDATE_ADDRESS

        state.expected_field = "line1"

    elif reason_code in {
        "CUSTOMER_NOT_REACHABLE",
        "FUTURE_DELIVERY_REQUESTED"
    }:

        state.active_action = ActionType.REATTEMPT

        state.expected_field = "date"

    return TurnResult(
        state=state,

        messages=[
            get_opening_message(
                reason_code,
                state.language
            )
        ]
    )


def respond(
    state: ConversationState,
    key: str,
    **values
) -> TurnResult:

    return TurnResult(
        state=state,

        messages=[
            reply(
                key,
                state.language,
                **values
            )
        ]
    )


def invalidate_proposal(
    state: ConversationState
):

    state.proposal = None

    state.stage = "COLLECTING"


def create_proposal(
    state: ConversationState,
    action_type: ActionType,
    payload: dict
) -> TurnResult:

    validated = validate_payload(
        action_type,
        payload
    )

    state.proposal_version += 1

    state.execution_notice_sent = False

    state.execution_completed = False

    state.proposal = ActionProposal(
        version=state.proposal_version,

        action_type=action_type,

        payload=validated
    )

    state.stage = "AWAITING_CONFIRMATION"

    state.active_action = action_type

    state.expected_field = None

    state.draft = dict(validated)

    if action_type == ActionType.REATTEMPT:

        return respond(
            state,

            "confirm_reattempt",

            date=validated["date"],

            slot=localized_slot(
                validated["slot"],
                state.language
            )
        )

    if action_type == ActionType.UPDATE_ADDRESS:

        address = ", ".join(
            validated[field]

            for field in [
                "line1",
                "city",
                "pincode",
                "landmark"
            ]

            if validated.get(field)
        )

        return respond(
            state,
            "confirm_address",
            address=address
        )

    if action_type == ActionType.SWITCH_TO_PREPAID:

        return respond(
            state,
            "confirm_prepaid"
        )

    if action_type == ActionType.CONFIRM_RTO:

        return respond(
            state,
            "confirm_rto"
        )

    raise ActionValidationError(
        "Unsupported proposal"
    )