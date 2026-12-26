import logging

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, exists
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings

from app.database.models import (
    Conversation,
    EvalCredential,
    Message,
    NdrEvent,
    OptOut,
    ScheduledJob,
    Shipment,
    TimelineEvent
)

from app.integrations.tms.exceptions import (
    TMSRequestError
)

from app.services.conversation_service import (
    ConversationService,
    ConversationBusyError
)

from app.repositories.brand_repository import (
    get_brand_policy, has_automated_actions, BrandPolicyDataError
)
from app.agent.brand_messages import GENERIC_REMINDER
from app.schemas.actions import ActionType

from app.services.ingestion import (
    IngestionService
)


logger = logging.getLogger(__name__)


REMINDERS = {
    "en": (
        "A quick reminder about your delivery. "
        "Would you like us to help arrange "
        "another delivery attempt?"
    ),
    "hi": (
        "आपकी डिलीवरी के बारे में एक छोटा सा "
        "रिमाइंडर। क्या हम दोबारा डिलीवरी "
        "की व्यवस्था करने में आपकी मदद करें?"
    ),
    "hinglish": (
        "Aapki delivery ke liye ek reminder. "
        "Kya hum dobara delivery arrange "
        "karne mein aapki help karein?"
    ),
    "ta": (
        "உங்கள் டெலிவரி குறித்த ஒரு நினைவூட்டல். "
        "மீண்டும் டெலிவரி செய்ய ஏற்பாடு "
        "செய்யலாமா?"
    )
}


def utc_now():

    return datetime.now(timezone.utc)


def reminder_text(language: str) -> str:

    return REMINDERS.get(
        language,
        REMINDERS["en"]
    )


def followup_allowed(
    status: str,
    opted_out: bool,
    human_takeover: bool,
    has_customer_reply: bool
) -> bool:

    return (
        status == "ACTIVE"
        and not opted_out
        and not human_takeover
        and not has_customer_reply
    )


def recovery_delay(attempt: int) -> int:

    # 60 seconds, 120 seconds, 240 seconds...
    # Maximum delay: 15 minutes.
    return min(
        60 * (2 ** max(0, attempt - 1)),
        900
    )

class BackgroundService:

    def __init__(
        self,
        session_factory,
        tms_client,
        tenant_id,
        customer_hash_secret: str,
        conversation_service=None
    ):

        self.session_factory = session_factory

        self.tms = tms_client

        self.tenant_id = tenant_id

        self.ingestion = IngestionService(
            tms_client=tms_client,
            session_factory=session_factory,
            customer_hash_secret=customer_hash_secret
        )

        self.conversations = (
            conversation_service
            or ConversationService(
                session_factory=session_factory,
                tms_client=tms_client
            )
        )

    async def poll_ndrs(self):

        stats = await self.ingestion.sync_ndrs(
            api_key=self.tms.api_key,
            tenant_name="Dellivery Pilot"
        )

        logger.info(
            "NDR poll completed: %s",
            stats
        )

        return stats

    async def _close_stale_ndr(
        self,
        ndr_event_id
    ):

        async with (
            self.session_factory.begin()
            as session
        ):

            ndr = (
                await session.execute(
                    select(NdrEvent)
                    .where(
                        NdrEvent.id == ndr_event_id,
                        NdrEvent.tenant_id
                        == self.tenant_id
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()

            if ndr is None:
                return

            ndr.status = "CLOSED"

            session.add(
                TimelineEvent(
                    shipment_id=ndr.shipment_id,
                    event_type="NDR_STALE",
                    actor="SYSTEM",
                    details={
                        "ndr_event_id": str(ndr.id)
                    }
                )
            )

    async def activate_pending_ndrs(self):

        async with self.session_factory() as session:

            statement = (
                select(
                    NdrEvent.id,
                    Shipment.awb
                )
                .join(
                    Shipment,
                    Shipment.id
                    == NdrEvent.shipment_id
                )
                .where(
                    NdrEvent.tenant_id
                    == self.tenant_id,
                    Shipment.tenant_id
                    == self.tenant_id,
                    NdrEvent.status == "OPEN",
                    ~exists().where(
                        Conversation.ndr_event_id
                        == NdrEvent.id
                    )
                )
                .order_by(
                    NdrEvent.received_at,
                    NdrEvent.attempted_at
                )
                .limit(
                    settings.WORKER_CONTACT_BATCH_SIZE
                )
            )

            candidates = (
                await session.execute(
                    statement
                )
            ).all()

        started = 0

        for ndr_event_id, awb in candidates:

            try:

                # Recheck the shipment before contacting.
                remote = await self.tms.get_shipment(
                    awb
                )

                if (
                    not isinstance(remote, dict)
                    or remote.get("awb") != awb
                    or not isinstance(
                        remote.get("status"),
                        str
                    )
                    or not isinstance(
                        remote.get("opted_out"),
                        bool
                    )
                ):

                    logger.warning(
                        "Invalid shipment response"
                    )

                    continue

                # Avoid contacting customers for shipments
                # that are no longer in NDR.
                if remote["status"] != "NDR":

                    await self._close_stale_ndr(
                        ndr_event_id
                    )

                    continue

                if remote["opted_out"]:

                    async with (
                        self.session_factory.begin()
                        as session
                    ):

                        ndr = await session.get(
                            NdrEvent,
                            ndr_event_id
                        )

                        shipment = (
                            await session.execute(
                                select(Shipment)
                                .where(
                                    Shipment.id
                                    == ndr.shipment_id
                                )
                                .with_for_update()
                            )
                        ).scalar_one()

                        shipment.opted_out = True

                result = (
                    await self.conversations.start_for_ndr(
                        ndr_event_id
                    )
                )

                if result.messages:

                    started += 1

            except TMSRequestError as exc:

                status = getattr(
                    exc,
                    "status_code",
                    getattr(exc, "status", None)
                )

                if status == 404:

                    await self._close_stale_ndr(
                        ndr_event_id
                    )

                else:

                    logger.warning(
                        "TMS rejected shipment lookup"
                    )

            except Exception as exc:

                logger.warning(
                    "NDR activation failed: %s",
                    type(exc).__name__
                )

        return started

    async def _insert_job(
        self,
        session,
        conversation_id,
        job_type,
        run_at
    ):

        statement = insert(
            ScheduledJob
        ).values(
            conversation_id=conversation_id,
            job_type=job_type,
            run_at=run_at,
            status="PENDING",
            attempts=0
        )

        statement = (
            statement.on_conflict_do_nothing(
                index_elements=[
                    ScheduledJob.conversation_id,
                    ScheduledJob.job_type
                ]
            )
        )

        await session.execute(statement)

    @staticmethod
    def _recovery_needed(conversation):

        state = conversation.agent_state or {}

        if state.get("execution_completed"):

            return False

        if not state.get("proposal"):

            return False

        stage = state.get("stage")

        if stage == "OPTED_OUT":

            # Local opt-out must remain effective,
            # even if the TMS write is uncertain.
            return True

        return (
            stage == "CONFIRMED"
            and not conversation.human_takeover
            and not conversation.opted_out
            and conversation.status
            == "ACTION_PENDING"
        )

    async def seed_jobs(
        self,
        now=None
    ):

        now = now or utc_now()

        async with (
            self.session_factory.begin()
            as session
        ):

            statement = (
                select(Conversation)
                .join(
                    NdrEvent,
                    NdrEvent.id
                    == Conversation.ndr_event_id
                )
                .where(
                    NdrEvent.tenant_id
                    == self.tenant_id,

                    # Evaluation conversations have
                    # their own explicit interaction flow.
                    ~exists().where(
                        EvalCredential.conversation_id
                        == Conversation.id
                    ),

                    Conversation.status.in_([
                        "ACTIVE",
                        "ACTION_PENDING",
                        "OPTED_OUT"
                    ])
                )
            )

            conversations = (
                await session.execute(
                    statement
                )
            ).scalars().all()

            for conversation in conversations:

                if (
                    conversation.status == "ACTIVE"
                    and conversation.contacted_at
                    is not None
                    and not conversation.reminder_sent
                    and not conversation.opted_out
                    and not conversation.human_takeover
                ):

                    has_reply = (
                        await session.execute(
                            select(Message.id)
                            .where(
                                Message.conversation_id
                                == conversation.id,
                                Message.sender
                                == "CUSTOMER"
                            )
                            .limit(1)
                        )
                    ).first() is not None

                    if not has_reply:

                        await self._insert_job(
                            session=session,
                            conversation_id=conversation.id,
                            job_type="REMINDER",
                            run_at=(
                                conversation.contacted_at
                                + timedelta(
                                    minutes=settings
                                    .WORKER_REMINDER_MINUTES
                                )
                            )
                        )

                if (
                    settings.WORKER_AUTO_RECOVER
                    and self._recovery_needed(
                        conversation
                    )
                ):

                    await self._insert_job(
                        session=session,
                        conversation_id=conversation.id,
                        job_type=(
                            f"RECOVER_ACTION:"
                            f"{conversation.proposal_version}"
                        ),
                        run_at=now
                    )

    async def _run_followup(
        self,
        job_id,
        conversation_id,
        now
    ):

        # Reuse the same advisory lock introduced
        # in Phase 6C for incoming customer messages.
        async with self.conversations._turn_lock(
            conversation_id
        ):

            async with (
                self.session_factory.begin()
                as session
            ):

                job = (
                    await session.execute(
                        select(ScheduledJob)
                        .where(
                            ScheduledJob.id == job_id
                        )
                        .with_for_update()
                    )
                ).scalar_one_or_none()

                if (
                    job is None
                    or job.status != "PENDING"
                    or job.run_at > now
                ):

                    return

                conversation = (
                    await session.execute(
                        select(Conversation)
                        .where(
                            Conversation.id
                            == conversation_id
                        )
                        .with_for_update()
                    )
                ).scalar_one()

                ndr = await session.get(
                    NdrEvent,
                    conversation.ndr_event_id
                )

                if ndr.tenant_id != self.tenant_id:

                    job.status = "CANCELLED"

                    return

                if await session.get(
                    EvalCredential,
                    conversation.id
                ) is not None:

                    job.status = "CANCELLED"

                    return

                shipment = (
                    await session.execute(
                        select(Shipment)
                        .where(
                            Shipment.id == ndr.shipment_id
                        )
                        .with_for_update()
                    )
                ).scalar_one()

                opted_out_record = (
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

                customer_reply = (
                    await session.execute(
                        select(Message.id)
                        .where(
                            Message.conversation_id
                            == conversation.id,
                            Message.sender
                            == "CUSTOMER"
                        )
                        .limit(1)
                    )
                ).first()

                allowed = followup_allowed(
                    status=conversation.status,
                    opted_out=(
                        conversation.opted_out
                        or shipment.opted_out
                        or opted_out_record is not None
                    ),
                    human_takeover=(
                        conversation.human_takeover
                    ),
                    has_customer_reply=(
                        customer_reply is not None
                    )
                )

                if not allowed:

                    job.status = "CANCELLED"

                    return

                try:
                    policy = await get_brand_policy(
                        session, shipment.tenant_id, shipment.brand
                    )
                except BrandPolicyDataError:
                    policy = None
                if (
                    policy is None
                    or not policy.allows_language(conversation.language)
                    or not has_automated_actions(policy)
                ):
                    conversation.status = "HANDOFF"
                    conversation.human_takeover = True
                    conversation.intent = None
                    conversation.agent_state = {
                        **(conversation.agent_state or {}),
                        "stage": "HANDOFF",
                        "proposal": None,
                        "active_action": None,
                        "draft": {},
                        "expected_field": None,
                    }
                    conversation.updated_at = now
                    job.status = "CANCELLED"
                    session.add(TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="BRAND_POLICY_HANDOFF",
                        actor="SYSTEM",
                        details={"conversation_id": str(conversation.id),
                                 "reason": "BRAND_AUTOMATION_UNAVAILABLE"},
                    ))
                    return

                if job.job_type == "REMINDER":
                    if conversation.reminder_sent:

                        job.status = "CANCELLED"

                        return

                    text = (
                        reminder_text(conversation.language)
                        if policy.allows_action(ActionType.REATTEMPT)
                        else GENERIC_REMINDER[conversation.language]
                    )

                    session.add(
                        Message(
                            conversation_id=conversation.id,
                            sender="AGENT",
                            text=text,
                            masked_text=text,
                            language=conversation.language
                        )
                    )

                    conversation.reminder_sent = True

                    session.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="REMINDER_SENT",
                            actor="AGENT",
                            details={
                                "conversation_id": str(
                                    conversation.id
                                )
                            }
                        )
                    )

                    await self._insert_job(
                        session=session,
                        conversation_id=conversation.id,
                        job_type="NO_REPLY_HANDOFF",
                        run_at=(
                            now + timedelta(
                                minutes=settings
                                .WORKER_HANDOFF_MINUTES
                            )
                        )
                    )

                elif (
                    job.job_type == "NO_REPLY_HANDOFF"
                ):

                    if not conversation.reminder_sent:

                        job.status = "CANCELLED"

                        return

                    conversation.status = "HANDOFF"

                    conversation.human_takeover = True

                    conversation.agent_state = {
                        **(conversation.agent_state or {}),
                        "stage": "HANDOFF"
                    }

                    session.add(
                        TimelineEvent(
                            shipment_id=shipment.id,
                            event_type="NO_REPLY_ESCALATED",
                            actor="SYSTEM",
                            details={
                                "conversation_id": str(
                                    conversation.id
                                ),
                                "reason": "NO_CUSTOMER_REPLY"
                            }
                        )
                    )

                else:

                    job.status = "CANCELLED"

                    return

                job.attempts += 1

                job.status = "DONE"

                conversation.updated_at = now

    async def _mark_recovery_failed(
        self,
        session,
        job,
        conversation
    ):

        job.status = "FAILED"

        ndr = await session.get(
            NdrEvent,
            conversation.ndr_event_id
        )

        session.add(
            TimelineEvent(
                shipment_id=ndr.shipment_id,
                event_type="ACTION_RECOVERY_EXHAUSTED",
                actor="SYSTEM",
                details={
                    "conversation_id": str(
                        conversation.id
                    ),
                    "proposal_version": (
                        conversation.proposal_version
                    ),
                    "attempts": job.attempts
                }
            )
        )

    async def _run_recovery(
        self,
        job_id,
        conversation_id,
        now
    ):

        if not settings.WORKER_AUTO_RECOVER:

            return

        # Transaction 1:
        # Claim the job before making an external request.
        async with (
            self.session_factory.begin()
            as session
        ):

            job = (
                await session.execute(
                    select(ScheduledJob)
                    .where(
                        ScheduledJob.id == job_id
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()

            if (
                job is None
                or job.status != "PENDING"
                or job.run_at > now
            ):

                return

            conversation = await session.get(
                Conversation,
                conversation_id
            )

            ndr = await session.get(
                NdrEvent,
                conversation.ndr_event_id
            )

            if (
                ndr.tenant_id != self.tenant_id
                or await session.get(
                    EvalCredential,
                    conversation_id
                ) is not None
            ):

                job.status = "CANCELLED"

                return

            expected_job_type = (
                f"RECOVER_ACTION:"
                f"{conversation.proposal_version}"
            )

            if job.job_type != expected_job_type:

                job.status = "CANCELLED"

                return

            if not self._recovery_needed(
                conversation
            ):

                job.status = (
                    "DONE"
                    if (
                        conversation.agent_state or {}
                    ).get("execution_completed")
                    else "CANCELLED"
                )

                return

            if (
                job.attempts
                >= settings.WORKER_RECOVERY_MAX_ATTEMPTS
            ):

                await self._mark_recovery_failed(
                    session,
                    job,
                    conversation
                )

                return

            job.attempts += 1

            claimed_attempt = job.attempts

            # A temporary lease prevents another worker
            # from immediately claiming this job.
            job.run_at = now + timedelta(
                minutes=10
            )

        # Transaction 2:
        # Use the existing Phase 6C recovery method.
        busy = False

        try:

            await self.conversations.resume_pending(
                conversation_id
            )

        except ConversationBusyError:

            busy = True

        except Exception as exc:

            logger.warning(
                "Action recovery failed: %s",
                type(exc).__name__
            )

        # Transaction 3:
        # Inspect the durable outcome.
        async with (
            self.session_factory.begin()
            as session
        ):

            job = (
                await session.execute(
                    select(ScheduledJob)
                    .where(
                        ScheduledJob.id == job_id
                    )
                    .with_for_update()
                )
            ).scalar_one()

            if (
                job.status != "PENDING"
                or job.attempts != claimed_attempt
            ):

                return

            conversation = (
                await session.execute(
                    select(Conversation)
                    .where(
                        Conversation.id
                        == conversation_id
                    )
                    .with_for_update()
                )
            ).scalar_one()

            if job.job_type != (
                f"RECOVER_ACTION:"
                f"{conversation.proposal_version}"
            ):

                job.status = "CANCELLED"

                return

            state = conversation.agent_state or {}

            if state.get("execution_completed"):

                job.status = "DONE"

                return

            if not self._recovery_needed(
                conversation
            ):

                job.status = "CANCELLED"

                return

            if busy:

                # Concurrency conflicts should not
                # consume the TMS retry budget.
                job.attempts = max(
                    0,
                    job.attempts - 1
                )

                job.run_at = utc_now() + timedelta(
                    seconds=5
                )

                return

            if (
                job.attempts
                >= settings.WORKER_RECOVERY_MAX_ATTEMPTS
            ):

                await self._mark_recovery_failed(
                    session,
                    job,
                    conversation
                )

                return

            job.run_at = utc_now() + timedelta(
                seconds=recovery_delay(
                    job.attempts
                )
            )

    async def process_due_jobs(
        self,
        now=None
    ):

        now = now or utc_now()

        async with self.session_factory() as session:

            statement = (
                select(
                    ScheduledJob.id,
                    ScheduledJob.conversation_id,
                    ScheduledJob.job_type
                )
                .join(
                    Conversation,
                    Conversation.id
                    == ScheduledJob.conversation_id
                )
                .join(
                    NdrEvent,
                    NdrEvent.id
                    == Conversation.ndr_event_id
                )
                .where(
                    NdrEvent.tenant_id
                    == self.tenant_id,

                    ScheduledJob.status
                    == "PENDING",

                    ScheduledJob.run_at <= now,

                    ~exists().where(
                        EvalCredential.conversation_id
                        == Conversation.id
                    )
                )
                .order_by(
                    ScheduledJob.run_at
                )
                .limit(
                    settings.WORKER_JOB_BATCH_SIZE
                )
            )

            if not settings.WORKER_AUTO_RECOVER:

                statement = statement.where(
                    ScheduledJob.job_type.in_([
                        "REMINDER",
                        "NO_REPLY_HANDOFF"
                    ])
                )

            jobs = (
                await session.execute(
                    statement
                )
            ).all()

        processed = 0

        for job_id, conversation_id, job_type in jobs:

            try:

                if job_type.startswith(
                    "RECOVER_ACTION:"
                ):

                    await self._run_recovery(
                        job_id,
                        conversation_id,
                        now
                    )

                else:

                    await self._run_followup(
                        job_id,
                        conversation_id,
                        now
                    )

                processed += 1

            except ConversationBusyError:

                # Another request currently owns the
                # conversation lock. Try next cycle.
                continue

            except Exception as exc:

                logger.warning(
                    "Scheduled job failed: %s",
                    type(exc).__name__
                )

        return processed