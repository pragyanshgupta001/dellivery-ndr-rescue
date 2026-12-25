from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.encryption import CredentialCipher

from app.database.models import (
    EvalCredential,
    NdrEvent,
    Shipment
)

from app.repositories.ndr_repository import (
    get_or_create_tenant,
    import_ndr_event
)

from app.schemas.ndr import NdrRecord

from app.services.conversation_service import (
    ConversationService
)


class EvaluationNotFoundError(Exception):
    pass


class EvaluationDataError(Exception):
    pass


class EvaluationService:

    def __init__(
        self,
        session_factory,
        tms_factory,
        cipher: CredentialCipher,
        customer_hash_secret: str
    ):

        self.session_factory = session_factory
        self.tms_factory = tms_factory
        self.cipher = cipher
        self.customer_hash_secret = customer_hash_secret

    async def _find_ndr(
        self,
        tms,
        awb: str
    ) -> NdrRecord:

        records = await tms.get_ndr_by_awb(awb)

        matches = [
            record
            for record in records
            if isinstance(record, dict)
            and record.get("awb") == awb
        ]

        # Defensive fallback if the upstream API
        # unexpectedly ignores the AWB filter.
        if not matches and records:

            async for record in tms.iter_ndrs():

                if record.get("awb") == awb:

                    matches.append(record)

        if not matches:

            raise EvaluationNotFoundError(
                "No open NDR found for shipment"
            )

        try:

            validated_records = [
                NdrRecord.model_validate(record)
                for record in matches
            ]

        except ValidationError:

            raise EvaluationDataError(
                "Invalid NDR data received from TMS"
            ) from None

        # Select the latest event if multiple NDRs
        # exist for the same shipment.
        return max(
            validated_records,
            key=lambda record: (
                record.attempted_at,
                record.attempt_no
            )
        )

    async def _import_ndr(
        self,
        api_key: str,
        record: NdrRecord,
        opted_out: bool
    ) -> UUID:

        async with (
            self.session_factory.begin()
            as session
        ):

            tenant_id = await get_or_create_tenant(
                session=session,
                api_key=api_key,
                name="Evaluation Tenant"
            )

            await import_ndr_event(
                session=session,
                tenant_id=tenant_id,
                record=record,
                customer_hash_secret=(
                    self.customer_hash_secret
                )
            )

            query = select(NdrEvent).where(
                NdrEvent.tenant_id == tenant_id,
                NdrEvent.ndr_id == record.ndr_id
            )

            ndr_event = (
                await session.execute(query)
            ).scalar_one()

            # Respect existing opt-out state
            # received from the TMS.
            if opted_out:

                shipment_query = (
                    select(Shipment)
                    .where(
                        Shipment.id == ndr_event.shipment_id,
                        Shipment.tenant_id == tenant_id
                    )
                    .with_for_update()
                )

                shipment = (
                    await session.execute(
                        shipment_query
                    )
                ).scalar_one()

                shipment.opted_out = True

            return ndr_event.id

    async def _store_credential(
        self,
        conversation_id: UUID,
        api_key: str
    ):

        encrypted_key = self.cipher.encrypt(
            conversation_id,
            api_key
        )

        async with (
            self.session_factory.begin()
            as session
        ):

            statement = insert(
                EvalCredential
            ).values(
                conversation_id=conversation_id,
                encrypted_api_key=encrypted_key
            )

            statement = (
                statement.on_conflict_do_update(
                    index_elements=[
                        EvalCredential.conversation_id
                    ],
                    set_={
                        "encrypted_api_key": encrypted_key
                    }
                )
            )

            await session.execute(statement)

    async def _load_credential(
        self,
        conversation_id: UUID
    ) -> str:

        async with self.session_factory() as session:

            credential = await session.get(
                EvalCredential,
                conversation_id
            )

            if credential is None:

                raise EvaluationNotFoundError(
                    "Evaluation conversation not found"
                )

            encrypted_key = credential.encrypted_api_key

        return self.cipher.decrypt(
            conversation_id,
            encrypted_key
        )

    async def start_conversation(
        self,
        awb: str,
        api_key: str
    ):

        async with self.tms_factory(api_key) as tms:

            # Always fetch the actual NDR from the TMS.
            record = await self._find_ndr(
                tms,
                awb
            )

            shipment = await tms.get_shipment(awb)

            if (
                not isinstance(shipment, dict)
                or shipment.get("awb") != awb
                or not isinstance(
                    shipment.get("opted_out"),
                    bool
                )
            ):

                raise EvaluationDataError(
                    "Invalid shipment data received from TMS"
                )

            ndr_event_id = await self._import_ndr(
                api_key=api_key,
                record=record,
                opted_out=shipment["opted_out"]
            )

            service = ConversationService(
                session_factory=self.session_factory,
                tms_client=tms
            )

            result = await service.start_for_ndr(
                ndr_event_id
            )

            await self._store_credential(
                conversation_id=result.conversation_id,
                api_key=api_key
            )

            return result

    async def send_message(
        self,
        conversation_id: UUID,
        text: str
    ):

        api_key = await self._load_credential(
            conversation_id
        )

        async with self.tms_factory(api_key) as tms:

            service = ConversationService(
                session_factory=self.session_factory,
                tms_client=tms
            )

            result = await service.receive_message(
                conversation_id,
                text
            )

            return result