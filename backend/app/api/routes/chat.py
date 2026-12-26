from uuid import UUID

from fastapi import (
    APIRouter,
    Depends
)

from app.api.routes.ops import (
    SafeOpsRoute
)

from app.api.ops_dependencies import (
    require_chat_access,
    get_pilot_service
)

from app.services.ops_service import (
    OpsService
)

from app.schemas.ops import (
    ChatView,
    TextRequest
)

from app.schemas.evaluation import (
    CustomerMessageResponse,
    AgentMessageResponse
)


router = APIRouter(
    prefix="/api/chat",
    tags=["Customer Chat"],
    route_class=SafeOpsRoute,

    dependencies=[
        Depends(require_chat_access)
    ]
)


@router.get(
    "/{id}",
    response_model=ChatView
)
async def get_chat(
    id: UUID,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    return await service.get_chat(id)


@router.post(
    "/{id}/messages",
    response_model=CustomerMessageResponse
)
async def send_message(
    id: UUID,
    body: TextRequest,
    service: OpsService = Depends(
        get_pilot_service
    )
):

    result = (
        await service.send_customer_message(
            id,
            body.text
        )
    )

    return CustomerMessageResponse(
        messages=[
            AgentMessageResponse(
                text=text
            )
            for text in result.messages
        ]
    )