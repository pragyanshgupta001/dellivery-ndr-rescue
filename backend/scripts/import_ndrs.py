import argparse
import asyncio

from redis.asyncio import Redis

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker
)

from app.core.config import settings

from app.integrations.tms.client import TMSClient

from app.integrations.tms.rate_limiter import (
    RateLimiter
)

from app.services.ingestion import IngestionService


async def main(limit: int | None):

    database_url = (
        settings.DATABASE_URL.get_secret_value()
    )

    api_key = settings.TMS_API_KEY.get_secret_value()

    hash_secret = (
        settings.CUSTOMER_HASH_SECRET.get_secret_value()
    )

    if not all([
        database_url,
        api_key,
        hash_secret
    ]):
        raise RuntimeError(
            "Required settings are missing"
        )

    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
        hide_parameters=True
    )

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False
    )

    redis_client = Redis.from_url(
        settings.REDIS_URL
    )

    try:

        limiter = RateLimiter(
            redis_client=redis_client,
            limit=settings.TMS_RATE_LIMIT
        )

        async with TMSClient(
            base_url=settings.TMS_BASE_URL,
            api_key=api_key,
            rate_limiter=limiter,
            max_retries=settings.TMS_MAX_RETRIES
        ) as tms:

            service = IngestionService(
                tms_client=tms,
                session_factory=session_factory,
                customer_hash_secret=hash_secret
            )

            result = await service.sync_ndrs(
                api_key=api_key,
                limit=limit
            )

            print("NDR ingestion completed")

            for key, value in result.items():
                print(f"{key}: {value}")

    finally:

        await redis_client.aclose()
        await engine.dispose()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit",
        type=int,
        default=5
    )

    args = parser.parse_args()

    if args.limit < 0:
        parser.error("Limit cannot be negative")

    limit = (
        None if args.limit == 0
        else args.limit
    )

    asyncio.run(main(limit))