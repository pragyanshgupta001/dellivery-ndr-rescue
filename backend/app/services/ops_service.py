import unicodedata

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import (
    select,
    exists,
    func
)

from app.agent.resolver import (
    start_conversation
)

from app.repositories.brand_repository import (
    get_brand_policy, has_automated_actions, BrandPolicyDataError
)

from app.agent.safety import (
    project_safe_utterance
)

from app.database.models import (
    Conversation,
    EvalCredential,
    Message,
    NdrEvent,
    OptOut,
    Shipment,
    TimelineEvent,
    TmsAction
)


class OpsNotFoundError(Exception):
    pass


class OpsConflictError(Exception):
    pass


class OpsPolicyError(Exception):
    pass


def utc_now():

    return datetime.now(timezone.utc)


RECOVERY_ACTIONS = [
    "REATTEMPT",
    "UPDATE_ADDRESS",
    "SWITCH_TO_PREPAID"
]


def has_restricted_offer(text: str) -> bool:

    normalized = unicodedata.normalize(
        "NFKC",
        text
    ).casefold()

    restricted_terms = [
        "refund",
        "discount",
        "cashback",
        "रिफंड",
        "छूट",
        "पैसे वापस",
        "தள்ளுபடி",
        "பணம் திரும்ப"
    ]

    return any(
        term in normalized
        for term in restricted_terms
    )


class OpsService:

    def __init__(
        self,
        session_factory,
        tenant_id,
        conversation_service
    ):

        self.session_factory = session_factory
        self.tenant_id = tenant_id

        self.conversations = (
            conversation_service
        )

    def _ndr_query(self):

        return (
            select(
                NdrEvent,
                Shipment,
                Conversation
            )
            .select_from(NdrEvent)
            .join(
                Shipment,
                Shipment.id == NdrEvent.shipment_id
            )
            .outerjoin(
                Conversation,
                Conversation.ndr_event_id
                == NdrEvent.id
            )
            .where(
                NdrEvent.tenant_id
                == self.tenant_id,

                Shipment.tenant_id
                == self.tenant_id,

                ~exists().where(
                    EvalCredential.conversation_id
                    == Conversation.id
                )
            )
        )

    async def _get_context(
        self,
        session,
        conversation_id,
        lock=False
    ):

        statement = (
            select(
                Conversation,
                NdrEvent,
                Shipment
            )
            .select_from(Conversation)
            .join(
                NdrEvent,
                NdrEvent.id
                == Conversation.ndr_event_id
            )
            .join(
                Shipment,
                Shipment.id
                == NdrEvent.shipment_id
            )
            .where(
                Conversation.id == conversation_id,

                NdrEvent.tenant_id
                == self.tenant_id,

                Shipment.tenant_id
                == self.tenant_id,

                ~exists().where(
                    EvalCredential.conversation_id
                    == Conversation.id
                )
            )
        )

        if lock:

            statement = statement.with_for_update(
                of=[Conversation, Shipment]
            )

        result = (
            await session.execute(
                statement
            )
        ).one_or_none()

        if result is None:

            raise OpsNotFoundError(
                "Conversation not found"
            )

        return result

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

        result = (
            await session.execute(
                select(OptOut.id)
                .where(
                    OptOut.tenant_id
                    == shipment.tenant_id,
                    OptOut.customer_ref
                    == shipment.customer_ref
                )
                .limit(1)
            )
        ).first()

        return result is not None

    async def list_ndrs(
        self,
        page=1,
        per_page=20,
        status=None,
        brand=None,
        reason_code=None,
        q=None
    ):

        query = self._ndr_query()

        if status == "UNCONTACTED":

            query = query.where(
                Conversation.id.is_(None)
            )

        elif status:

            query = query.where(
                Conversation.status == status
            )

        if brand:

            query = query.where(
                func.lower(Shipment.brand)
                == brand.lower()
            )

        if reason_code:

            query = query.where(
                NdrEvent.reason_code
                == reason_code
            )

        if q:

            query = query.where(
                func.lower(
                    Shipment.awb
                ).contains(
                    q.lower(),
                    autoescape=True
                )
            )

        async with self.session_factory() as session:

            total = (
                await session.execute(
                    select(func.count())
                    .select_from(
                        query.subquery()
                    )
                )
            ).scalar_one()

            query = (
                query.order_by(
                    NdrEvent.attempted_at.desc(),
                    NdrEvent.id.desc()
                )
                .offset(
                    (page - 1) * per_page
                )
                .limit(per_page)
            )

            rows = (
                await session.execute(query)
            ).all()

            items = []

            for ndr, shipment, conversation in rows:

                items.append({
                    "ndr_event_id": ndr.id,
                    "ndr_id": ndr.ndr_id,

                    "shipment_id": shipment.id,
                    "awb": shipment.awb,
                    "brand": shipment.brand,

                    "reason_code": ndr.reason_code,
                    "attempt_no": ndr.attempt_no,
                    "attempted_at": ndr.attempted_at,

                    "ndr_status": ndr.status,
                    "shipment_status": shipment.status,

                    "conversation_id": (
                        conversation.id
                        if conversation
                        else None
                    ),

                    "conversation_status": (
                        conversation.status
                        if conversation
                        else "UNCONTACTED"
                    ),

                    "language": (
                        conversation.language
                        if conversation
                        else shipment.preferred_language
                    ),

                    "contacted_at": (
                        conversation.contacted_at
                        if conversation
                        else None
                    ),

                    "human_takeover": (
                        conversation.human_takeover
                        if conversation
                        else False
                    )
                })

            return {
                "items": items,
                "page": page,
                "per_page": per_page,
                "total": total
            }

    async def _get_messages(
        self,
        session,
        conversation_id,
        masked=True
    ):

        statement = (
            select(Message)
            .where(
                Message.conversation_id
                == conversation_id
            )
            .order_by(
                Message.created_at,
                Message.id
            )
        )

        messages = (
            await session.execute(
                statement
            )
        ).scalars().all()

        return [
            {
                "id": message.id,
                "sender": message.sender,

                "text": (
                    message.masked_text
                    or "[REDACTED]"
                    if masked
                    else message.text
                ),

                "language": message.language,
                "created_at": message.created_at
            }
            for message in messages
        ]

    async def _get_timeline(
        self,
        session,
        shipment_id
    ):

        statement = (
            select(TimelineEvent)
            .where(
                TimelineEvent.shipment_id
                == shipment_id
            )
            .order_by(
                TimelineEvent.created_at,
                TimelineEvent.id
            )
        )

        events = (
            await session.execute(
                statement
            )
        ).scalars().all()

        return [
            {
                "event_type": event.event_type,
                "actor": event.actor,
                "created_at": event.created_at
            }
            for event in events
        ]

    async def get_shipment_timeline(
        self,
        shipment_id
    ):

        async with self.session_factory() as session:

            shipment = (
                await session.execute(
                    select(Shipment).where(
                        Shipment.id == shipment_id,
                        Shipment.tenant_id
                        == self.tenant_id
                    )
                )
            ).scalar_one_or_none()

            if shipment is None:

                raise OpsNotFoundError(
                    "Shipment not found"
                )

            return await self._get_timeline(
                session,
                shipment_id
            )

    async def get_conversation(
        self,
        conversation_id
    ):

        async with self.session_factory() as session:

            conversation, ndr, shipment = (
                await self._get_context(
                    session,
                    conversation_id
                )
            )

            actions = (
                await session.execute(
                    select(TmsAction)
                    .where(
                        TmsAction.conversation_id
                        == conversation.id
                    )
                    .order_by(
                        TmsAction.created_at
                    )
                )
            ).scalars().all()

            return {
                "conversation_id": conversation.id,
                "shipment_id": shipment.id,

                "awb": shipment.awb,
                "brand": shipment.brand,

                "reason_code": ndr.reason_code,

                "status": conversation.status,
                "language": conversation.language,

                "intent": conversation.intent,
                "outcome": conversation.outcome,

                "human_takeover": (
                    conversation.human_takeover
                ),

                "opted_out": (
                    await self._is_opted_out(
                        session,
                        conversation,
                        shipment
                    )
                ),

                "reminder_sent": (
                    conversation.reminder_sent
                ),

                "contacted_at": (
                    conversation.contacted_at
                ),

                "resolved_at": (
                    conversation.resolved_at
                ),

                "messages": (
                    await self._get_messages(
                        session,
                        conversation.id,
                        masked=True
                    )
                ),

                "timeline": (
                    await self._get_timeline(
                        session,
                        shipment.id
                    )
                ),

                "actions": [
                    {
                        "action_type": action.action_type,
                        "status": action.status,
                        "attempts": action.attempts,
                        "proposal_version": (
                            action.proposal_version
                        ),
                        "completed_at": (
                            action.completed_at
                        )
                    }
                    for action in actions
                ]
            }

    async def get_metrics(self):

        recovered = exists().where(
            TmsAction.conversation_id
            == Conversation.id,

            TmsAction.status == "SUCCEEDED",

            TmsAction.action_type.in_(
                RECOVERY_ACTIONS
            )
        )

        contacted = (
            Conversation.contacted_at.is_not(None)
        )

        resolved = (
            Conversation.resolved_at.is_not(None)
        )

        duration_minutes = (
            func.extract(
                "epoch",
                Conversation.resolved_at
                - Conversation.contacted_at
            ) / 60.0
        )

        valid_duration = (
            contacted
            & resolved
            & (
                Conversation.resolved_at
                >= Conversation.contacted_at
            )
        )

        statement = (
            self._ndr_query()
            .with_only_columns(

                func.count(
                    NdrEvent.id
                ).label("total_ndrs"),

                func.count(
                    Conversation.id
                ).filter(
                    contacted
                ).label("contacted"),

                func.count(
                    Conversation.id
                ).filter(
                    resolved
                ).label("resolved"),

                func.count(
                    Conversation.id
                ).filter(
                    contacted & recovered
                ).label("rescued"),

                func.count(
                    Conversation.id
                ).filter(
                    Conversation.status
                    == "ACTION_PENDING"
                ).label("pending_actions"),

                func.count(
                    Conversation.id
                ).filter(
                    Conversation.human_takeover
                    .is_(True)
                ).label("human_takeover"),

                func.avg(
                    duration_minutes
                ).filter(
                    valid_duration
                ).label(
                    "average_resolution_minutes"
                ),

                func.percentile_cont(
                    0.5
                ).within_group(
                    duration_minutes
                ).filter(
                    valid_duration
                ).label(
                    "median_resolution_minutes"
                )
            )
        )

        async with self.session_factory() as session:

            row = (
                await session.execute(
                    statement
                )
            ).mappings().one()

            result = dict(row)

        result["rescued_pct"] = (
            round(
                result["rescued"]
                / result["contacted"]
                * 100,
                2
            )
            if result["contacted"]
            else 0.0
        )

        for field in [
            "average_resolution_minutes",
            "median_resolution_minutes"
        ]:

            if result[field] is not None:

                result[field] = round(
                    float(result[field]),
                    2
                )

        return result

    async def _ensure_contact_allowed(
        self,
        session,
        conversation,
        shipment
    ):

        if await self._is_opted_out(
            session,
            conversation,
            shipment
        ):

            raise OpsConflictError(
                "Customer has opted out"
            )

        if conversation.status == "ACTION_PENDING":

            raise OpsConflictError(
                "Pending TMS action requires reconciliation"
            )

        if conversation.status not in {
            "ACTIVE",
            "AWAITING_CONFIRMATION",
            "HANDOFF"
        }:

            raise OpsConflictError(
                "Conversation is not active"
            )

    def _reset_agent_state(
        self,
        conversation,
        ndr,
        shipment,
        stage
    ):

        result = start_conversation(
            reason_code=ndr.reason_code,
            language=conversation.language,
            payment_mode=shipment.payment_mode,
            address=shipment.address
        )

        state = result.state

        # Invalidate any previous unconfirmed proposal.
        state.proposal_version = (
            conversation.proposal_version + 1
        )

        state.stage = stage

        conversation.agent_state = (
            state.model_dump(mode="json")
        )

        conversation.proposal_version = (
            state.proposal_version
        )

        conversation.intent = (
            getattr(
                state.active_action,
                "value",
                state.active_action
            )
            if state.active_action
            else None
        )

    @staticmethod
    def _control_response(
        conversation
    ):

        return {
            "conversation_id": conversation.id,
            "status": conversation.status,
            "human_takeover": (
                conversation.human_takeover
            )
        }

    async def takeover(
        self,
        conversation_id
    ):

        async with self.conversations._turn_lock(
            conversation_id
        ):

            async with (
                self.session_factory.begin()
                as session
            ):

                conversation, ndr, shipment = (
                    await self._get_context(
                        session,
                        conversation_id,
                        lock=True
                    )
                )

                await self._ensure_contact_allowed(
                    session,
                    conversation,
                    shipment
                )

                if conversation.human_takeover:

                    return self._control_response(
                        conversation
                    )

                self._reset_agent_state(
                    conversation,
                    ndr,
                    shipment,
                    stage="HANDOFF"
                )

                conversation.human_takeover = True

                conversation.status = "HANDOFF"

                conversation.updated_at = utc_now()

                session.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="HUMAN_TAKEOVER",
                        actor="HUMAN",
                        details={
                            "conversation_id": str(
                                conversation.id
                            )
                        }
                    )
                )

                return self._control_response(
                    conversation
                )

    async def release(
        self,
        conversation_id
    ):

        async with self.conversations._turn_lock(
            conversation_id
        ):

            async with (
                self.session_factory.begin()
                as session
            ):

                conversation, ndr, shipment = (
                    await self._get_context(
                        session,
                        conversation_id,
                        lock=True
                    )
                )

                await self._ensure_contact_allowed(
                    session,
                    conversation,
                    shipment
                )

                if not conversation.human_takeover:

                    return self._control_response(
                        conversation
                    )

                try:
                    policy = await get_brand_policy(
                        session, shipment.tenant_id, shipment.brand
                    )
                except BrandPolicyDataError:
                    raise OpsConflictError("Brand policy requires correction") from None
                if (
                    not policy.allows_language(conversation.language)
                    or not has_automated_actions(policy)
                ):
                    raise OpsConflictError("Brand policy requires human handling")

                self._reset_agent_state(
                    conversation,
                    ndr,
                    shipment,
                    stage="COLLECTING"
                )

                if conversation.intent and not policy.allows_action(conversation.intent):
                    conversation.agent_state = {
                        **conversation.agent_state,
                        "active_action": None,
                        "expected_field": None,
                        "draft": {},
                    }
                    conversation.intent = None

                conversation.human_takeover = False

                conversation.status = "ACTIVE"

                conversation.updated_at = utc_now()

                session.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="AI_CONTROL_RESUMED",
                        actor="HUMAN",
                        details={
                            "conversation_id": str(
                                conversation.id
                            )
                        }
                    )
                )

                return self._control_response(
                    conversation
                )

    async def send_human_message(
        self,
        conversation_id,
        text
    ):

        if has_restricted_offer(text):

            raise OpsPolicyError(
                "Message contains restricted offer terminology"
            )

        async with self.conversations._turn_lock(
            conversation_id
        ):

            async with (
                self.session_factory.begin()
                as session
            ):

                conversation, ndr, shipment = (
                    await self._get_context(
                        session,
                        conversation_id,
                        lock=True
                    )
                )

                await self._ensure_contact_allowed(
                    session,
                    conversation,
                    shipment
                )

                if (
                    not conversation.human_takeover
                    or conversation.status != "HANDOFF"
                ):

                    raise OpsConflictError(
                        "Take over the conversation first"
                    )

                masked_text = (
                    project_safe_utterance(text)
                    or "[REDACTED]"
                )

                message = Message(
                    conversation_id=conversation.id,

                    sender="HUMAN",

                    text=text,
                    masked_text=masked_text,

                    language=conversation.language
                )

                session.add(message)

                await session.flush()

                conversation.updated_at = utc_now()

                session.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="HUMAN_MESSAGE_SENT",
                        actor="HUMAN",
                        details={
                            "conversation_id": str(
                                conversation.id
                            )
                        }
                    )
                )

                return {
                    "id": message.id,
                    "sender": message.sender,
                    "text": masked_text,
                    "language": message.language,
                    "created_at": message.created_at
                }

    async def get_chat(
        self,
        conversation_id
    ):

        async with self.session_factory() as session:

            conversation, ndr, shipment = (
                await self._get_context(
                    session,
                    conversation_id
                )
            )

            return {
                "conversation_id": conversation.id,

                "brand": shipment.brand,
                "status": conversation.status,
                "language": conversation.language,

                "human_takeover": (
                    conversation.human_takeover
                ),

                "opted_out": (
                    await self._is_opted_out(
                        session,
                        conversation,
                        shipment
                    )
                ),

                "messages": (
                    await self._get_messages(
                        session,
                        conversation.id,
                        masked=False
                    )
                )
            }

    async def send_customer_message(
        self,
        conversation_id,
        text
    ):

        # Verify tenant and channel scope before
        # delivering the customer message.
        async with self.session_factory() as session:

            await self._get_context(
                session,
                conversation_id
            )

        return await self.conversations.receive_message(
            conversation_id,
            text
        )