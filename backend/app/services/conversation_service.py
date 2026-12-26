import hashlib
import hmac

from contextlib import asynccontextmanager

from dataclasses import dataclass

from datetime import datetime, timezone

from uuid import UUID

from sqlalchemy import select, text

from sqlalchemy.dialects.postgresql import insert

from app.database.models import (
    Tenant,
    Shipment,
    NdrEvent,
    Conversation,
    Message,
    OptOut,
    TimelineEvent,
    TmsAction
)

from app.agent.conversation_state import (
    ConversationState,
    ActionProposal
)

from app.agent.resolver import (
    ConversationResolver,
    start_conversation
)

from app.agent.safety import (
    is_stop_request,
    detect_safety_intent,
    project_safe_utterance
)

from app.agent.replies import (
    reply,
    localized_slot
)

from app.schemas.actions import ActionType

from app.services.action_executor import ActionExecutor
from app.repositories.brand_repository import (
    get_brand_policy, has_automated_actions, BrandPolicyDataError
)
from app.agent.brand_messages import (
    brand_opening, policy_handoff_message, RESTRICTED_REFUND_REPLY
)
from app.agent.language import detect_language, normalize_language


class ConversationNotFoundError(ValueError):
    pass


class ConversationBusyError(RuntimeError):
    pass


@dataclass
class ConversationReply:

    conversation_id: UUID

    messages: list[str]


STAGE_STATUS = {
    "COLLECTING": "ACTIVE",

    "AWAITING_CONFIRMATION": "AWAITING_CONFIRMATION",

    "CONFIRMED": "ACTION_PENDING",

    "OPTED_OUT": "OPTED_OUT",

    "CLOSED": "CLOSED",

    "HANDOFF": "HANDOFF"
}


class ConversationService:

    def __init__(
        self,
        session_factory,
        tms_client,
        resolver=None
    ):

        self.session_factory = session_factory

        self.tms = tms_client

        self.resolver = resolver or ConversationResolver(
            pincode_checker=tms_client.check_pincode
        )

        self.executor = ActionExecutor(
            tms_client=tms_client,

            session_factory=session_factory
        )

    @asynccontextmanager
    async def _turn_lock(
        self,
        conversation_id: UUID
    ):

        digest = hashlib.blake2b(
            conversation_id.bytes,

            digest_size=8
        ).digest()

        lock_key = int.from_bytes(
            digest,

            byteorder="big",

            signed=True
        )

        async with self.session_factory.begin() as guard:

            acquired = await guard.scalar(

                text(
                    "SELECT pg_try_advisory_xact_lock("
                    "CAST(:lock_key AS bigint))"
                ),

                {
                    "lock_key": lock_key
                }
            )

            if not acquired:

                raise ConversationBusyError(
                    "Another turn is being processed"
                )

            yield

    async def _verify_tenant(
        self,
        session,
        tenant_id: UUID
    ):

        tenant = await session.get(
            Tenant,

            tenant_id
        )

        fingerprint = hashlib.sha256(
            self.tms.api_key.encode("utf-8")
        ).hexdigest()

        if (
            tenant is None

            or not hmac.compare_digest(
                tenant.api_key_fingerprint,

                fingerprint
            )
        ):

            raise ConversationNotFoundError(
                "Conversation or shipment not found"
            )


    async def _load_context(
        self,
        session,
        conversation_id: UUID
    ):

        conversation = await session.get(
            Conversation,

            conversation_id,

            with_for_update=True
        )

        if conversation is None:

            raise ConversationNotFoundError(
                "Conversation not found"
            )

        ndr = await session.get(
            NdrEvent,

            conversation.ndr_event_id
        )

        if ndr is None:

            raise ConversationNotFoundError(
                "NDR not found"
            )

        shipment = await session.get(
            Shipment,

            ndr.shipment_id,

            with_for_update=True
        )

        if (
            shipment is None

            or shipment.tenant_id != ndr.tenant_id
        ):

            raise ConversationNotFoundError(
                "Shipment not found"
            )

        await self._verify_tenant(
            session,

            shipment.tenant_id
        )

        return conversation, ndr, shipment

    async def _is_opted_out(
        self,
        session,
        conversation,
        shipment
    ):

        if (
            conversation.opted_out

            or shipment.opted_out
        ):

            return True

        existing = await session.scalar(

            select(OptOut.id).where(

                OptOut.tenant_id
                == shipment.tenant_id,

                OptOut.customer_ref
                == shipment.customer_ref
            )
        )

        return existing is not None


    async def _record_opt_out(
        self,
        session,
        conversation,
        shipment
    ):

        statement = insert(OptOut).values(

            tenant_id=shipment.tenant_id,

            customer_ref=shipment.customer_ref

        ).on_conflict_do_nothing(

            index_elements=[
                "tenant_id",
                "customer_ref"
            ]
        )

        await session.execute(statement)

        conversation.opted_out = True

        shipment.opted_out = True

        conversation.outcome = "OPT_OUT"

        conversation.resolved_at = datetime.now(
            timezone.utc
        )

    def _timeline(
        self,
        session,
        conversation,
        shipment,
        event_type: str,
        actor: str,
        details: dict | None = None
    ):

        session.add(

            TimelineEvent(
                shipment_id=shipment.id,

                event_type=event_type,

                actor=actor,

                details={
                    "conversation_id": str(
                        conversation.id
                    ),

                    **(details or {})
                }
            )
        )


    def _save_message(
        self,
        session,
        conversation,
        shipment,
        sender: str,
        message: str,
        language: str,
        private: bool = False
    ):

        if sender == "CUSTOMER":

            masked_text = (
                project_safe_utterance(message)

                or "[MASKED]"
            )

        elif private:

            masked_text = "[ADDRESS DETAILS REDACTED]"

        else:

            masked_text = message

        session.add(

            Message(
                conversation_id=conversation.id,

                sender=sender,

                text=message,

                masked_text=masked_text,

                language=language
            )
        )

        event_type = (

            "CUSTOMER_MESSAGE_RECEIVED"

            if sender == "CUSTOMER"

            else "AGENT_MESSAGE_SENT"
        )

        self._timeline(
            session,

            conversation,

            shipment,

            event_type,

            sender
        )


    def _save_state(
        self,
        conversation,
        state: ConversationState
    ):

        conversation.agent_state = (
            state.model_dump(mode="json")
        )

        conversation.language = state.language

        conversation.proposal_version = (
            state.proposal_version
        )

        conversation.intent = (

            state.active_action.value

            if state.active_action

            else None
        )

        conversation.status = STAGE_STATUS[
            state.stage
        ]

    def _brand_handoff(self, session, conversation, shipment, state, reason):
        state.stage = "HANDOFF"
        state.proposal = None
        state.active_action = None
        state.draft = {}
        state.expected_field = None
        conversation.human_takeover = True
        self._save_state(conversation, state)
        self._timeline(
            session, conversation, shipment, "BRAND_POLICY_HANDOFF", "SYSTEM",
            {"reason": reason},
        )
        return policy_handoff_message(state.language)

    async def start_for_ndr(
        self,
        ndr_event_id: UUID
    ) -> ConversationReply:

        async with self.session_factory.begin() as session:

            ndr = await session.get(
                NdrEvent,

                ndr_event_id,

                with_for_update=True
            )

            if ndr is None:

                raise ConversationNotFoundError(
                    "NDR not found"
                )

            shipment = await session.get(
                Shipment,

                ndr.shipment_id,

                with_for_update=True
            )

            if (
                shipment is None

                or shipment.tenant_id != ndr.tenant_id
            ):

                raise ConversationNotFoundError(
                    "Shipment not found"
                )

            await self._verify_tenant(
                session,

                shipment.tenant_id
            )

            existing = await session.scalar(

                select(Conversation).where(

                    Conversation.ndr_event_id
                    == ndr.id
                )
            )

            if existing is not None:

                if (
                    await self._is_opted_out(
                        session,
                        existing,
                        shipment
                    )

                    or existing.human_takeover
                ):

                    return ConversationReply(
                        conversation_id=existing.id,

                        messages=[]
                    )

                # Only replay the initial greeting
                # if the customer has not replied.
                customer_message = await session.scalar(

                    select(Message.id).where(

                        Message.conversation_id
                        == existing.id,

                        Message.sender == "CUSTOMER"
                    ).limit(1)
                )

                messages = []

                if (
                    customer_message is None

                    and existing.status == "ACTIVE"
                ):

                    opening = await session.scalar(

                        select(Message.text).where(

                            Message.conversation_id
                            == existing.id,

                            Message.sender == "AGENT"
                        ).order_by(
                            Message.created_at
                        ).limit(1)
                    )

                    if opening:

                        messages.append(opening)

                return ConversationReply(
                    conversation_id=existing.id,

                    messages=messages
                )
            if ndr.status.upper() != "OPEN":

                raise ValueError(
                    "NDR is no longer open"
                )

            policy = None
            try:
                policy = await get_brand_policy(
                    session, shipment.tenant_id, shipment.brand
                )
            except BrandPolicyDataError:
                pass

            preferred = shipment.preferred_language
            language = (
                normalize_language(preferred) if preferred
                else policy.default_language if policy else "en"
            )
            result = start_conversation(
                reason_code=ndr.reason_code,
                language=language,

                payment_mode=shipment.payment_mode,

                address=shipment.address
            )

            state = result.state

            conversation = Conversation(
                ndr_event_id=ndr.id,

                language=state.language,

                status="ACTIVE",

                agent_state=state.model_dump(
                    mode="json"
                ),

                proposal_version=0
            )

            session.add(conversation)

            await session.flush()

            opted_out = await self._is_opted_out(
                session,

                conversation,

                shipment
            )

            if opted_out:

                state.stage = "OPTED_OUT"

                conversation.opted_out = True

                self._save_state(
                    conversation,

                    state
                )

                return ConversationReply(
                    conversation_id=conversation.id,

                    messages=[]
                )

            if (
                policy is None
                or not policy.allows_language(state.language)
                or not has_automated_actions(policy)
            ):
                result.messages = [self._brand_handoff(
                    session, conversation, shipment, state,
                    "BRAND_AUTOMATION_UNAVAILABLE",
                )]
            else:
                if state.active_action and not policy.allows_action(state.active_action):
                    state.active_action = None
                    state.draft = {}
                    state.expected_field = None
                self._save_state(conversation, state)
                result.messages = [
                    brand_opening(policy, state.language, message)
                    for message in result.messages
                ]

            conversation.contacted_at = datetime.now(
                timezone.utc
            )

            self._timeline(
                session,

                conversation,

                shipment,

                "CONVERSATION_STARTED",

                "SYSTEM"
            )

            for message in result.messages:

                self._save_message(
                    session,

                    conversation,

                    shipment,

                    "AGENT",

                    message,

                    state.language
                )

            return ConversationReply(
                conversation_id=conversation.id,

                messages=result.messages
            )

    async def receive_message(
        self,
        conversation_id: UUID,
        message: str
    ) -> ConversationReply:

        message = message.strip()

        if not message or len(message) > 2000:

            raise ValueError(
                "Invalid message length"
            )

        async with self._turn_lock(
            conversation_id
        ):

            messages, action = await self._process_turn(
                conversation_id,

                message
            )

            if action is not None:

                final_messages = await self._execute_action(
                    conversation_id,

                    action
                )

                messages.extend(
                    final_messages
                )

            return ConversationReply(
                conversation_id=conversation_id,

                messages=messages
            )


    async def _process_turn(
        self,
        conversation_id: UUID,
        message: str
    ):

        async with self.session_factory.begin() as session:

            conversation, ndr, shipment = (
                await self._load_context(
                    session,

                    conversation_id
                )
            )

            if await self._is_opted_out(
                session,

                conversation,

                shipment
            ):

                return [], None

            state = ConversationState.model_validate(
                conversation.agent_state
            )

            if (
                state.stage == "CLOSED"

                and not is_stop_request(message)
            ):

                return [], None

            self._save_message(
                session,

                conversation,

                shipment,

                "CUSTOMER",

                message,

                state.language
            )

            # Human takeover takes priority
            # over normal automated replies.
            # STOP is still processed.
            if (
                conversation.human_takeover

                and not is_stop_request(message)
            ):

                return [], None

            # STOP, closed conversations and existing confirmed actions retain
            # their original safety/reconciliation paths.
            policy = None
            safety_intent = detect_safety_intent(message)
            enforce_policy = (
                safety_intent not in {"OPT_OUT", "ABUSE", "REFUND_DISCOUNT"}
                and state.stage not in {"CONFIRMED", "CLOSED", "OPTED_OUT", "HANDOFF"}
            )
            if enforce_policy:
                try:
                    policy = await get_brand_policy(
                        session, shipment.tenant_id, shipment.brand
                    )
                except BrandPolicyDataError:
                    pass
                language = detect_language(message, state.language)
                if (
                    policy is None
                    or not policy.allows_language(language)
                    or not has_automated_actions(policy)
                ):
                    state.language = language
                    response = self._brand_handoff(
                        session, conversation, shipment, state,
                        "BRAND_AUTOMATION_UNAVAILABLE",
                    )
                    self._save_message(
                        session, conversation, shipment, "AGENT", response, state.language
                    )
                    return [response], None

            result = await self.resolver.handle_turn(
                previous_state=state,
                message=message
            )

            new_state = result.state
            if safety_intent == "REFUND_DISCOUNT" and result.messages:
                try:
                    refund_policy = await get_brand_policy(
                        session, shipment.tenant_id, shipment.brand
                    )
                except BrandPolicyDataError:
                    refund_policy = None
                if (
                    refund_policy is None
                    or not refund_policy.allows_action(ActionType.REATTEMPT)
                    or not refund_policy.allows_action(ActionType.CONFIRM_RTO)
                    or not refund_policy.allows_language(new_state.language)
                ):
                    result.messages = [RESTRICTED_REFUND_REPLY[new_state.language]]
                    # The fixed safety reply does not offer restricted actions.
                    # Transfer rather than continuing a restricted conversation.
                    self._brand_handoff(
                        session, conversation, shipment, new_state,
                        "BRAND_REFUND_REQUEST_HANDOFF",
                    )
            if enforce_policy and new_state.stage not in {"CLOSED", "OPTED_OUT", "HANDOFF"}:
                proposed = result.ready_action or new_state.proposal
                action_type = proposed.action_type if proposed else new_state.active_action
                if (
                    not policy.allows_language(new_state.language)
                    or (action_type and not policy.allows_action(action_type))
                ):
                    response = self._brand_handoff(
                        session, conversation, shipment, new_state,
                        "BRAND_ACTION_OR_LANGUAGE_RESTRICTED",
                    )
                    self._save_message(
                        session, conversation, shipment, "AGENT", response, new_state.language
                    )
                    return [response], None
            self._save_state(
                conversation,

                new_state
            )

            action = result.ready_action

            messages = list(result.messages)

            if new_state.stage == "OPTED_OUT":

                await self._record_opt_out(
                    session,

                    conversation,

                    shipment
                )

            elif new_state.stage == "HANDOFF":

                conversation.human_takeover = True

            elif (
                new_state.stage == "CLOSED"

                and state.stage != "CLOSED"
            ):

                conversation.outcome = "CLOSED_POLITELY"

                conversation.resolved_at = datetime.now(
                    timezone.utc
                )

            if action is not None:

                self._timeline(
                    session,

                    conversation,

                    shipment,

                    "ACTION_CONFIRMED",

                    "CUSTOMER",

                    {
                        "action_type": action.action_type.value,

                        "proposal_version": action.version
                    }
                )

                if action.action_type != ActionType.OPT_OUT:

                    # Suppress the preliminary
                    # Phase 6B request-ready reply.
                    # Wait for actual TMS execution.
                    messages = []

            private = (

                new_state.stage
                == "AWAITING_CONFIRMATION"

                and new_state.active_action
                == ActionType.UPDATE_ADDRESS
            )

            for response in messages:

                self._save_message(
                    session,

                    conversation,

                    shipment,

                    "AGENT",

                    response,

                    new_state.language,

                    private=private
                )

            return messages, action

    async def _execute_action(
        self,
        conversation_id: UUID,
        action: ActionProposal
    ) -> list[str]:

        error_code = None

        try:

            await self.executor.execute(

                conversation_id=conversation_id,

                proposal_version=action.version,

                action_type=action.action_type,

                payload=action.payload,

                confirmed=(
                    action.action_type
                    != ActionType.OPT_OUT
                )
            )

        except Exception as exc:

            # Never expose raw provider errors
            # or sensitive request payloads.
            error_code = type(exc).__name__

        return await self._finalize_action(
            conversation_id,

            action,

            error_code
        )

    def _success_message(
        self,
        state: ConversationState,
        action: ActionProposal
    ) -> str | None:

        action_type = action.action_type

        if action_type == ActionType.REATTEMPT:

            return reply(
                "success_reattempt",

                state.language,

                date=action.payload["date"],

                slot=localized_slot(
                    action.payload["slot"],

                    state.language
                )
            )

        if action_type == ActionType.UPDATE_ADDRESS:

            return reply(
                "success_address",

                state.language
            )

        if action_type == ActionType.SWITCH_TO_PREPAID:

            return reply(
                "success_prepaid",

                state.language
            )

        if action_type == ActionType.CONFIRM_RTO:

            return reply(
                "success_rto",

                state.language
            )

        # STOP was already acknowledged.
        return None

    async def _finalize_action(
        self,
        conversation_id: UUID,
        action: ActionProposal,
        error_code: str | None
    ) -> list[str]:

        async with self.session_factory.begin() as session:

            conversation, ndr, shipment = (
                await self._load_context(
                    session,

                    conversation_id
                )
            )

            state = ConversationState.model_validate(
                conversation.agent_state
            )

            # Never finalize an outdated proposal.
            if (
                state.proposal is None

                or state.proposal.version != action.version

                or state.execution_completed
            ):

                return []

            action_record = await session.scalar(

                select(TmsAction).where(

                    TmsAction.conversation_id
                    == conversation_id,

                    TmsAction.proposal_version
                    == action.version
                )
            )

            succeeded = (

                action_record is not None

                and action_record.status == "SUCCEEDED"

                and action_record.action_type
                == action.action_type.value
            )

            is_stop = (
                action.action_type
                == ActionType.OPT_OUT
            )

            opted_out = await self._is_opted_out(
                session,

                conversation,

                shipment
            )

            automated_reply_allowed = (

                not opted_out

                and not conversation.human_takeover
            )

            # A refused new authorization is not an uncertain TMS write.
            if (
                error_code == "BrandActionDeniedError"
                and action_record is None
                and not is_stop
            ):
                response = self._brand_handoff(
                    session, conversation, shipment, state,
                    "BRAND_ACTION_OR_LANGUAGE_RESTRICTED",
                )
                if automated_reply_allowed:
                    self._save_message(
                        session, conversation, shipment, "AGENT", response, state.language
                    )
                    return [response]
                return []

            if not succeeded:
                self._timeline(
                    session,

                    conversation,

                    shipment,

                    "ACTION_REQUIRES_RECONCILIATION",

                    "SYSTEM",

                    {
                        "action_type": action.action_type.value,

                        "proposal_version": action.version,

                        "error_code": (
                            error_code
                            or "ACTION_NOT_SUCCEEDED"
                        )
                    }
                )

                if is_stop:

                    # Local opt-out remains effective.
                    # Never send an additional message.
                    return []

                conversation.status = "ACTION_PENDING"

                if (
                    automated_reply_allowed

                    and not state.execution_notice_sent
                ):

                    response = reply(
                        "execution_pending",

                        state.language
                    )

                    state.execution_notice_sent = True

                    conversation.agent_state = (
                        state.model_dump(mode="json")
                    )

                    self._save_message(
                        session,

                        conversation,

                        shipment,

                        "AGENT",

                        response,

                        state.language
                    )

                    return [response]

                return []

            # Actual durable execution success.
            state.execution_completed = True

            if is_stop or opted_out:

                state.stage = "OPTED_OUT"

                conversation.opted_out = True

            else:

                state.stage = "CLOSED"

            self._save_state(
                conversation,

                state
            )

            if not is_stop and not opted_out:

                conversation.status = "RESOLVED"

            conversation.outcome = (
                action.action_type.value
            )

            conversation.resolved_at = datetime.now(
                timezone.utc
            )

            self._timeline(
                session,

                conversation,

                shipment,

                "CONVERSATION_RESOLVED",

                "SYSTEM",

                {
                    "outcome": action.action_type.value,

                    "proposal_version": action.version
                }
            )

            if (
                is_stop

                or not automated_reply_allowed
            ):

                return []

            response = self._success_message(
                state,

                action
            )

            if response:

                self._save_message(
                    session,

                    conversation,

                    shipment,

                    "AGENT",

                    response,

                    state.language
                )

                return [response]

            return []

    async def resume_pending(
        self,
        conversation_id: UUID
    ) -> ConversationReply:

        async with self._turn_lock(
            conversation_id
        ):

            async with self.session_factory.begin() as session:

                conversation, ndr, shipment = (
                    await self._load_context(
                        session,

                        conversation_id
                    )
                )

                state = ConversationState.model_validate(
                    conversation.agent_state
                )

                action = state.proposal

                if (
                    action is None

                    or state.execution_completed

                    or state.stage not in {
                        "CONFIRMED",

                        "OPTED_OUT"
                    }
                ):

                    return ConversationReply(
                        conversation_id=conversation_id,

                        messages=[]
                    )

                if action.action_type != ActionType.OPT_OUT:

                    if (
                        conversation.human_takeover

                        or await self._is_opted_out(
                            session,

                            conversation,

                            shipment
                        )
                    ):

                        return ConversationReply(
                            conversation_id=conversation_id,

                            messages=[]
                        )

                elif state.stage != "OPTED_OUT":

                    return ConversationReply(
                        conversation_id=conversation_id,

                        messages=[]
                    )

            # The previous transaction is committed
            # before performing the external action.
            messages = await self._execute_action(
                conversation_id,

                action
            )

            return ConversationReply(
                conversation_id=conversation_id,

                messages=messages
            )