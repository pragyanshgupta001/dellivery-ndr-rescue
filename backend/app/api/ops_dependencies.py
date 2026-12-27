import hashlib

from app.api.demo_access import DEMO_CODE, demo_allowed, PublicDemoService

from uuid import UUID

from fastapi import (
    Depends,
    HTTPException,
    Request
)

from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)

from redis.asyncio import Redis

from sqlalchemy import select

from app.core.config import settings

from app.core.access import (
    verify_ops_token,
    verify_chat_token
)

from app.database.models import Tenant

from app.integrations.tms.client import TMSClient

from app.integrations.tms.rate_limiter import (
    RateLimiter
)

from app.services.conversation_service import (
    ConversationService
)

from app.services.ops_service import OpsService


bearer = HTTPBearer(
    auto_error=False
)


async def require_ops(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None
    = Depends(bearer)
):

    request.state.public_demo = False
    if credentials is not None and credentials.credentials == DEMO_CODE:
        if not settings.OPS_DEMO_ENABLED:
            raise HTTPException(401, "Public demo is disabled")
        if not demo_allowed(request):
            raise HTTPException(403, "Public demo is read-only. Use authorized operations access to make changes.")
        request.state.public_demo = True
        return

    expected_token = (
        settings.OPS_API_TOKEN
        .get_secret_value()
    )

    if not expected_token:

        raise HTTPException(
            status_code=503,
            detail="Operations access is not configured"
        )

    if (
        credentials is None
        or not verify_ops_token(
            credentials.credentials,
            expected_token
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid operations credentials",
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )


async def require_chat_access(
    id: UUID,

    credentials: HTTPAuthorizationCredentials | None
    = Depends(bearer)
):

    secret = (
        settings.CHAT_TOKEN_SECRET
        .get_secret_value()
    )

    if not secret:

        raise HTTPException(
            status_code=503,
            detail="Customer access is not configured"
        )

    if (
        credentials is None
        or not verify_chat_token(
            id,
            credentials.credentials,
            secret
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid or expired customer session",
            headers={
                "WWW-Authenticate": "Bearer"
            }
        )


async def get_pilot_service(
    request: Request
):
    if getattr(request.state, "public_demo", False):
        yield PublicDemoService()
        return


    api_key = (
        settings.TMS_API_KEY
        .get_secret_value()
    )

    if not api_key:

        raise HTTPException(
            status_code=503,
            detail="Pilot tenant is not configured"
        )

    session_factory = (
        request.app.state.session_factory
    )

    fingerprint = hashlib.sha256(
        api_key.encode()
    ).hexdigest()

    async with session_factory() as session:

        tenant_id = (
            await session.execute(
                select(Tenant.id).where(
                    Tenant.api_key_fingerprint
                    == fingerprint
                )
            )
        ).scalar_one_or_none()

    if tenant_id is None:

        raise HTTPException(
            status_code=503,
            detail="Pilot tenant has not been imported"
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

    rate_limiter = RateLimiter(
        redis_client=redis_client,
        limit=settings.TMS_RATE_LIMIT,
        window_seconds=60
    )

    try:

        async with TMSClient(
            base_url=str(settings.TMS_BASE_URL),
            api_key=api_key,
            rate_limiter=rate_limiter,
            max_retries=settings.TMS_MAX_RETRIES
        ) as tms:

            conversation_service = (
                ConversationService(
                    session_factory=session_factory,
                    tms_client=tms
                )
            )

            yield OpsService(
                session_factory=session_factory,
                tenant_id=tenant_id,
                conversation_service=(
                    conversation_service
                )
            )

    finally:

        await redis_client.aclose()