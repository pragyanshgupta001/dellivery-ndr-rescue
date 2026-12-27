import asyncio
import logging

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

from app.repositories.ndr_repository import (
    get_or_create_tenant
)

from app.services.background_service import (
    BackgroundService
)


logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s "
        "%(levelname)s "
        "%(message)s"
    )
)

# Avoid verbose HTTP request logging.
logging.getLogger("httpx").setLevel(
    logging.WARNING
)

logging.getLogger("httpcore").setLevel(
    logging.WARNING
)

logger = logging.getLogger(__name__)


async def periodic(
    name,
    interval,
    task
):

    if interval <= 0:

        raise ValueError(
            "Worker interval must be positive"
        )

    while True:

        try:

            await task()

        except asyncio.CancelledError:

            raise

        except Exception as exc:

            logger.warning(
                "%s cycle failed: %s",
                name,
                type(exc).__name__
            )

        await asyncio.sleep(interval)


async def main():

    if not settings.WORKER_ENABLED:

        logger.info(
            "Background worker disabled."
        )

        return

    api_key = settings.TMS_API_KEY.get_secret_value()

    if not api_key:

        logger.error(
            "TMS API key is missing."
        )

        return

    if min(
        settings.WORKER_POLL_SECONDS,
        settings.WORKER_TICK_SECONDS,
        settings.WORKER_CONTACT_BATCH_SIZE,
        settings.WORKER_JOB_BATCH_SIZE,
        settings.WORKER_REMINDER_MINUTES,
        settings.WORKER_HANDOFF_MINUTES,
        settings.WORKER_RECOVERY_MAX_ATTEMPTS
    ) <= 0:

        logger.error(
            "Invalid background worker configuration."
        )

        return

    engine = create_async_engine(
        settings.DATABASE_URL.get_secret_value(),
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=2,
        max_overflow=2,
        pool_timeout=30,
        connect_args={"timeout": 30},
        hide_parameters=True
    )

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False
    )

    redis_url = settings.REDIS_URL

    if hasattr(
        redis_url,
        "get_secret_value"
    ):

        redis_url = redis_url.get_secret_value()

    redis_client = Redis.from_url(
        redis_url
    )

    try:

        await redis_client.ping()

        async with (
            session_factory.begin()
            as session
        ):

            tenant_id = await get_or_create_tenant(
                session=session,
                api_key=api_key,
                name="Dellivery Pilot"
            )

        rate_limiter = RateLimiter(
            redis_client=redis_client,
            limit=settings.TMS_RATE_LIMIT,
            window_seconds=60
        )

        async with TMSClient(
            base_url=str(settings.TMS_BASE_URL),
            api_key=api_key,
            rate_limiter=rate_limiter,
            max_retries=settings.TMS_MAX_RETRIES
        ) as tms:

            service = BackgroundService(
                session_factory=session_factory,
                tms_client=tms,
                tenant_id=tenant_id,
                customer_hash_secret=(
                    settings.CUSTOMER_HASH_SECRET
                    .get_secret_value()
                )
            )

            async def activate():

                count = (
                    await service.activate_pending_ndrs()
                )

                if count:

                    logger.info(
                        "New conversations started: %d",
                        count
                    )

            async def run_jobs():

                await service.seed_jobs()

                count = (
                    await service.process_due_jobs()
                )

                if count:

                    logger.info(
                        "Scheduled jobs processed: %d",
                        count
                    )

            logger.info(
                "NDR background worker started"
            )

            logger.info(
                "Automatic TMS recovery enabled: %s",
                settings.WORKER_AUTO_RECOVER
            )

            tasks = [
                asyncio.create_task(
                    periodic(
                        name="NDR polling",
                        interval=(
                            settings.WORKER_POLL_SECONDS
                        ),
                        task=service.poll_ndrs
                    )
                ),
                asyncio.create_task(
                    periodic(
                        name="Conversation activation",
                        interval=(
                            settings.WORKER_TICK_SECONDS
                        ),
                        task=activate
                    )
                ),
                asyncio.create_task(
                    periodic(
                        name="Scheduled jobs",
                        interval=(
                            settings.WORKER_TICK_SECONDS
                        ),
                        task=run_jobs
                    )
                )
            ]

            try:

                await asyncio.gather(*tasks)

            finally:

                for task in tasks:

                    task.cancel()

                await asyncio.gather(
                    *tasks,
                    return_exceptions=True
                )

    finally:

        await redis_client.aclose()

        await engine.dispose()


if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Background worker stopped."
        )

    except Exception as exc:

        logger.error(
            "Worker startup failed: %s",
            type(exc).__name__
        )

        raise SystemExit(1) from None