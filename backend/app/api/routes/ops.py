import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query
)

from fastapi.exceptions import (
    RequestValidationError
)

from fastapi.routing import APIRoute

from app.core.config import settings

from app.core.access import (
    create_chat_token
)

from app.api.ops_dependencies import (
    require_ops,
    get_pilot_service
)

from app.services.conversation_service import (
    ConversationBusyError,
    ConversationNotFoundError
)

from app.services.ops_service import (
    OpsService,
    OpsNotFoundError,
    OpsConflictError,
    OpsPolicyError
)

from app.api.brand_dependencies import get_brand_config_service
from app.services.brand_config_service import BrandConfigService
from app.schemas.brand_management import (
    BrandSummary, BrandConfigView, BrandPolicyUpdate
)

from app.schemas.ops import (
    NdrPage,
    MetricsResponse,
    ConversationView,
    TimelineView,
    TextRequest,
    MessageView,
    ControlResponse,
    ChatTokenResponse
)


logger = logging.getLogger(__name__)


class SafeOpsRoute(APIRoute):

    def get_route_handler(self):

        handler = super().get_route_handler()

        async def safe_handler(request):

            try:

                response = await handler(request)

                response.headers[
                    "Cache-Control"
                ] = "no-store"

                return response

            except HTTPException:

                raise

            except RequestValidationError:

                raise HTTPException(
                    status_code=422,
                    detail="Invalid request"
                ) from None

            except (
                OpsNotFoundError,
                ConversationNotFoundError
            ):

                raise HTTPException(
                    status_code=404,
                    detail="Resource not found"
                ) from None

            except ConversationBusyError:

                raise HTTPException(
                    status_code=409,
                    detail="Conversation is busy. Retry shortly.",
                    headers={
                        "Retry-After": "1"
                    }
                ) from None

            except OpsConflictError as exc:

                raise HTTPException(
                    status_code=409,
                    detail=str(exc)
                ) from None

            except OpsPolicyError as exc:

                raise HTTPException(
                    status_code=422,
                    detail=str(exc)
                ) from None

            except Exception as exc:

                logger.error(
                    "Pilot API request failed: %s",
                    type(exc).__name__
                )

                raise HTTPException(
                    status_code=500,
                    detail="Internal server error"
                ) from None

        return safe_handler


router = APIRouter(
    prefix="/api/ops",
    tags=["Operations"],
    dependencies=[
        Depends(require_ops)
    ],
    route_class=SafeOpsRoute
)


@router.get(
    "/metrics",
    response_model=MetricsResponse
)
async def metrics(
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.get_metrics()


@router.get(
    "/ndrs",
    response_model=NdrPage
)
async def list_ndrs(

    page: int = Query(
        1,
        ge=1,
        le=10000
    ),

    per_page: int = Query(
        20,
        ge=1,
        le=100
    ),

    status: str | None = Query(
        None,
        max_length=40
    ),

    brand: str | None = Query(
        None,
        max_length=100
    ),

    reason_code: str | None = Query(
        None,
        max_length=80
    ),

    q: str | None = Query(
        None,
        max_length=64
    ),

    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.list_ndrs(
        page=page,
        per_page=per_page,
        status=status,
        brand=brand,
        reason_code=reason_code,
        q=q
    )


@router.get(
    "/conversations/{id}",
    response_model=ConversationView
)
async def get_conversation(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.get_conversation(id)


@router.get(
    "/shipments/{id}/timeline",
    response_model=list[TimelineView]
)
async def shipment_timeline(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.get_shipment_timeline(id)


@router.post(
    "/conversations/{id}/takeover",
    response_model=ControlResponse
)
async def takeover(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.takeover(id)


@router.post(
    "/conversations/{id}/release",
    response_model=ControlResponse
)
async def release(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.release(id)


@router.post(
    "/conversations/{id}/messages",
    response_model=MessageView
)
async def human_message(
    id: UUID,
    body: TextRequest,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.send_human_message(
        id,
        body.text
    )


@router.post(
    "/conversations/{id}/customer-session",
    response_model=ChatTokenResponse
)
async def customer_session(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    # Verify that the conversation exists and
    # belongs to the configured tenant.
    await service.get_conversation(id)

    secret = (
        settings.CHAT_TOKEN_SECRET
        .get_secret_value()
    )

    ttl = settings.CHAT_TOKEN_TTL_SECONDS

    if not secret or not 0 < ttl <= 86400:

        raise HTTPException(
            status_code=503,
            detail="Customer channel is not configured"
        )

    token = create_chat_token(
        conversation_id=id,
        secret=secret,
        ttl_seconds=ttl
    )

    return {
        "conversation_id": id,
        "token": token,
        "expires_in": ttl
    }

# Query parameter preserves the exact canonical brand, including spaces.
@router.get("/brands", response_model=list[BrandSummary])
async def brands(service: BrandConfigService = Depends(get_brand_config_service)):
    return await service.list_brands()


@router.get("/brand-config", response_model=BrandConfigView)
async def brand_config(
    brand: str = Query(..., min_length=1, max_length=100),
    service: BrandConfigService = Depends(get_brand_config_service),
):
    return await service.get_config(brand)


@router.put("/brand-config", response_model=BrandConfigView)
async def update_brand_config(
    policy: BrandPolicyUpdate,
    brand: str = Query(..., min_length=1, max_length=100),
    service: BrandConfigService = Depends(get_brand_config_service),
):
    return await service.update_config(brand, policy)
