from fastapi import HTTPException, Request

from redis.asyncio import Redis

from app.core.config import settings

from app.core.encryption import (
    CredentialCipher,
    CredentialEncryptionError
)

from app.integrations.tms.client import TMSClient

from app.integrations.tms.rate_limiter import (
    RateLimiter
)

from app.services.evaluation_service import (
    EvaluationService
)


async def get_eval_service(request: Request):

    if not settings.ENABLE_EVAL_ROUTES:

        raise HTTPException(
            status_code=404,
            detail="Not found"
        )

    try:

        cipher = CredentialCipher(
            settings.EVAL_KEY_ENCRYPTION_KEY
            .get_secret_value()
        )

    except CredentialEncryptionError:

        raise HTTPException(
            status_code=503,
            detail="Evaluation service unavailable"
        ) from None

    session_factory = (
        request.app.state.session_factory
    )

    redis_url = settings.REDIS_URL

    if hasattr(redis_url, "get_secret_value"):
        redis_url = redis_url.get_secret_value()

    redis_client = Redis.from_url(
        redis_url
    )

    rate_limiter = RateLimiter(
        redis_client=redis_client,
        limit=settings.TMS_RATE_LIMIT,
        window_seconds=60
    )

    def tms_factory(api_key: str):

        return TMSClient(
            base_url=str(settings.TMS_BASE_URL),
            api_key=api_key,
            rate_limiter=rate_limiter,
            max_retries=settings.TMS_MAX_RETRIES
        )

    try:

        yield EvaluationService(
            session_factory=session_factory,
            tms_factory=tms_factory,
            cipher=cipher,
            customer_hash_secret=(
                settings.CUSTOMER_HASH_SECRET
                .get_secret_value()
            )
        )

    finally:

        await redis_client.aclose()