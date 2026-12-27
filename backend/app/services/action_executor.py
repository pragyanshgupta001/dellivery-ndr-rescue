import hashlib
import hmac

from datetime import datetime, timezone
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.database.models import (
    Tenant,
    Shipment,
    NdrEvent,
    Conversation,
    TmsAction,
    TimelineEvent,
    OptOut
)

from app.schemas.actions import (
    ActionType,
    ActionStatus
)

from app.repositories.brand_repository import (
    get_brand_policy, BrandPolicyDataError
)

from app.services.action_utils import (
    ActionValidationError,
    ActionConflictError,
    validate_payload,
    validate_delivery_date,
    generate_payload_hash,
    generate_idempotency_key
)


ACTION_ENDPOINTS = {
    ActionType.REATTEMPT: "reattempt",
    ActionType.UPDATE_ADDRESS: "address",
    ActionType.SWITCH_TO_PREPAID: "payment-mode",
    ActionType.CONFIRM_RTO: "rto",
    ActionType.OPT_OUT: "opt-out"
}


class ActionExecutionError(RuntimeError):
    pass


class BrandActionDeniedError(ActionValidationError):
    """A new write was never authorized by the current brand policy."""
    pass


async def send_tms_action(
    tms,
    awb: str,
    action_type: ActionType,
    payload: dict,
    idempotency_key: str
):
    endpoint = ACTION_ENDPOINTS[action_type]

    safe_awb = quote(awb, safe="")

    return await tms.request(
        method="POST",
        path=f"/v1/shipments/{safe_awb}/{endpoint}",
        json=payload,
        idempotency_key=idempotency_key
    )

class ActionExecutor:

    def __init__(self, tms_client, session_factory):

        self.tms = tms_client
        self.session_factory = session_factory


    async def _load_scope(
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
            raise ActionValidationError(
                "Conversation not found"
            )

        ndr = await session.get(
            NdrEvent,
            conversation.ndr_event_id
        )

        if ndr is None:
            raise ActionValidationError("NDR not found")

        shipment = await session.get(
            Shipment,
            ndr.shipment_id,
            with_for_update=True
        )

        if (
            shipment is None
            or shipment.tenant_id != ndr.tenant_id
        ):
            raise ActionValidationError(
                "Shipment not found"
            )

        tenant = await session.get(
            Tenant,
            shipment.tenant_id
        )

        fingerprint = hashlib.sha256(
            self.tms.api_key.encode("utf-8")
        ).hexdigest()

        if (
            tenant is None
            or not hmac.compare_digest(
                fingerprint,
                tenant.api_key_fingerprint
            )
        ):
            raise ActionValidationError(
                "TMS tenant mismatch"
            )

        return conversation, shipment


    async def _check_action_allowed(
        self,
        session,
        conversation,
        shipment,
        action_type,
        proposal_version
    ):

        if action_type == ActionType.OPT_OUT:
            return

        if conversation.human_takeover:
            raise ActionValidationError(
                "Conversation is handled by an operator"
            )

        opted_out = await session.scalar(
            select(OptOut.id).where(
                OptOut.tenant_id == shipment.tenant_id,
                OptOut.customer_ref == shipment.customer_ref
            )
        )

        if (
            opted_out is not None
            or conversation.opted_out
            or shipment.opted_out
        ):
            raise ActionValidationError(
                "Customer has opted out"
            )

        if conversation.proposal_version != proposal_version:
            raise ActionConflictError(
                "Proposal is outdated"
            )

    async def _prepare_action(
        self,
        conversation_id: UUID,
        proposal_version: int,
        action_type: ActionType,
        payload: dict,
        confirmed: bool
    ) -> UUID:

        if (
            action_type != ActionType.OPT_OUT
            and not confirmed
        ):
            raise ActionValidationError(
                "Customer confirmation required"
            )

        payload = validate_payload(
            action_type,
            payload
        )

        payload_hash = generate_payload_hash(payload)

        async with self.session_factory.begin() as session:

            conversation, shipment = await self._load_scope(
                session,
                conversation_id
            )

            existing_action = await session.scalar(
                select(TmsAction).where(
                    TmsAction.conversation_id == conversation_id,
                    TmsAction.proposal_version == proposal_version
                )
            )

            if existing_action is not None:

                if (
                    existing_action.payload_hash != payload_hash
                    or existing_action.action_type != action_type.value
                ):
                    raise ActionConflictError(
                        "Proposal already has a different action"
                    )

                return existing_action.id

            await self._check_action_allowed(
                session,
                conversation,
                shipment,
                action_type,
                proposal_version
            )

            # The durable preparation transaction is the authorization cutoff.
            # Existing prepared actions are reconciled using their original key.
            if action_type != ActionType.OPT_OUT:
                try:
                    policy = await get_brand_policy(
                        session, shipment.tenant_id, shipment.brand, authorize=True
                    )
                except BrandPolicyDataError:
                    raise BrandActionDeniedError("Invalid brand policy") from None
                if (
                    not policy.allows_action(action_type)
                    or not policy.allows_language(conversation.language)
                ):
                    raise BrandActionDeniedError("Action restricted by brand policy")

                unresolved_action = await session.scalar(
                    select(TmsAction.id).where(
                        TmsAction.conversation_id == conversation_id,
                        TmsAction.status.in_([
                            ActionStatus.PENDING.value,
                            ActionStatus.UNKNOWN.value
                        ])
                    ).limit(1)
                )

                if unresolved_action is not None:
                    raise ActionConflictError(
                        "An earlier TMS action is unresolved"
                    )

            if action_type == ActionType.REATTEMPT:

                validate_delivery_date(
                    payload["date"]
                )

            elif action_type == ActionType.UPDATE_ADDRESS:

                pincode_result = await self.tms.check_pincode(
                    payload["pincode"]
                )

                if not pincode_result.get("valid"):
                    raise ActionValidationError(
                        "Invalid pincode"
                    )

                if not pincode_result.get("serviceable"):
                    raise ActionValidationError(
                        "Pincode is not serviceable"
                    )

            elif action_type == ActionType.SWITCH_TO_PREPAID:

                if shipment.payment_mode.upper() != "COD":
                    raise ActionValidationError(
                        "Shipment is not cash on delivery"
                    )

            elif action_type == ActionType.OPT_OUT:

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

            idempotency_key = generate_idempotency_key(
                conversation_id,
                proposal_version
            )

            action = TmsAction(
                conversation_id=conversation_id,
                proposal_version=proposal_version,
                action_type=action_type.value,
                idempotency_key=idempotency_key,
                payload=payload,
                payload_hash=payload_hash,
                status=ActionStatus.PENDING.value,
                attempts=0
            )

            session.add(action)

            await session.flush()

            session.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    event_type="ACTION_PREPARED",
                    actor="AGENT",
                    details={
                        "action_id": str(action.id),
                        "action_type": action_type.value
                    }
                )
            )

            return action.id

    async def _execute_prepared_action(
        self,
        conversation_id: UUID,
        action_id: UUID
    ) -> dict:

        error_code = None

        async with self.session_factory.begin() as session:

            conversation, shipment = await self._load_scope(
                session,
                conversation_id
            )

            action = await session.get(
                TmsAction,
                action_id,
                with_for_update=True
            )

            if (
                action is None
                or action.conversation_id != conversation_id
            ):
                raise ActionValidationError(
                    "Action not found"
                )

            if action.status == ActionStatus.SUCCEEDED.value:

                return {
                    "action_id": str(action.id),
                    "status": action.status,
                    "already_executed": True
                }

            action_type = ActionType(action.action_type)

            await self._check_action_allowed(
                session,
                conversation,
                shipment,
                action_type,
                action.proposal_version
            )

            action.attempts += 1

            try:

                await send_tms_action(
                    tms=self.tms,
                    awb=shipment.awb,
                    action_type=action_type,
                    payload=action.payload,
                    idempotency_key=action.idempotency_key
                )

                # Read authoritative state from TMS.
                remote_shipment = await self.tms.get_shipment(
                    shipment.awb
                )

                if remote_shipment["awb"] != shipment.awb:
                    raise ActionExecutionError(
                        "Unexpected TMS shipment"
                    )

                shipment.status = remote_shipment["status"]

                shipment.payment_mode = remote_shipment[
                    "payment_mode"
                ]

                shipment.address = remote_shipment["address"]

                shipment.next_attempt = remote_shipment.get(
                    "next_attempt"
                )

                shipment.opted_out = (
                    shipment.opted_out
                    or remote_shipment.get("opted_out", False)
                )

            except Exception as exc:

                # The remote write may already have succeeded.
                # Preserve the original idempotency key.

                action.status = ActionStatus.UNKNOWN.value

                error_code = type(exc).__name__

                action.error_code = error_code

                session.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="ACTION_OUTCOME_UNKNOWN",
                        actor="SYSTEM",
                        details={
                            "action_id": str(action.id),
                            "action_type": action.action_type,
                            "error_code": error_code
                        }
                    )
                )

            else:

                action.status = ActionStatus.SUCCEEDED.value

                action.completed_at = datetime.now(timezone.utc)

                action.error_code = None

                action.response_metadata = {
                    "shipment_status": shipment.status,
                    "payment_mode": shipment.payment_mode
                }

                session.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        event_type="TMS_ACTION_SUCCEEDED",
                        actor="SYSTEM",
                        details={
                            "action_id": str(action.id),
                            "action_type": action.action_type
                        }
                    )
                )

            result = {
                "action_id": str(action.id),
                "status": action.status,
                "already_executed": False
            }

        if error_code is not None:

            raise ActionExecutionError(
                "TMS action outcome requires reconciliation"
            )

        return result

    async def execute(
        self,
        conversation_id: UUID,
        proposal_version: int,
        action_type: ActionType,
        payload: dict,
        confirmed: bool = False
    ) -> dict:

        action_type = ActionType(action_type)

        action_id = await self._prepare_action(
            conversation_id=conversation_id,
            proposal_version=proposal_version,
            action_type=action_type,
            payload=payload,
            confirmed=confirmed
        )

        return await self._execute_prepared_action(
            conversation_id=conversation_id,
            action_id=action_id
        )