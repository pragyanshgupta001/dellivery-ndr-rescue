from pydantic import ValidationError

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.integrations.tms.client import TMSClient

from app.repositories.ndr_repository import (
    get_or_create_tenant,
    import_ndr_event
)

from app.schemas.ndr import NdrRecord


class IngestionService:

    def __init__(
        self,
        tms_client: TMSClient,
        session_factory: async_sessionmaker,
        customer_hash_secret: str
    ):

        self.tms = tms_client
        self.session_factory = session_factory
        self.customer_hash_secret = (
            customer_hash_secret
        )

    async def sync_ndrs(
        self,
        api_key: str,
        tenant_name: str = "Dellivery Pilot",
        limit: int | None = None
    ):

        stats = {
            "processed": 0,
            "imported": 0,
            "skipped": 0,
            "invalid": 0
        }

        async with self.session_factory.begin() as session:

            tenant_id = await get_or_create_tenant(
                session=session,
                api_key=api_key,
                name=tenant_name
            )

        async for raw_record in self.tms.iter_ndrs():

            stats["processed"] += 1

            try:

                record = NdrRecord.model_validate(
                    raw_record
                )

            except ValidationError:

                stats["invalid"] += 1

            else:

                async with (
                    self.session_factory.begin()
                    as session
                ):

                    imported = await import_ndr_event(
                        session=session,
                        tenant_id=tenant_id,
                        record=record,
                        customer_hash_secret=(
                            self.customer_hash_secret
                        )
                    )

                if imported:
                    stats["imported"] += 1

                else:
                    stats["skipped"] += 1

            if (
                limit is not None
                and stats["processed"] >= limit
            ):
                break

        return stats