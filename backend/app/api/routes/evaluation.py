import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException
)

from fastapi.exceptions import (
    RequestValidationError
)

from fastapi.routing import APIRoute

from app.api.dependencies import get_eval_service

from app.core.encryption import (
    CredentialEncryptionError
)

from app.integrations.tms.exceptions import (
    TMSRequestError,
    TMSUnavailableError,
    TMSProtocolError,
    TMSRateLimitError
)

from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationBusyError
)

from app.services.evaluation_service import (
    EvaluationService,
    EvaluationNotFoundError,
    EvaluationDataError
)

from app.schemas.evaluation import (
    StartConversationRequest,
    CustomerMessageRequest,
    AgentMessageResponse,
    StartConversationResponse,
    CustomerMessageResponse
)


logger = logging.getLogger(__name__)


class SafeEvaluationRoute(APIRoute):

    def get_route_handler(self):

        original_handler = (
            super().get_route_handler()
        )

        async def safe_handler(request):

            try:

                return await original_handler(
                    request
                )

            except HTTPException:
                raise

            except RequestValidationError:

                raise HTTPException(
                    status_code=422,
                    detail="Invalid request"
                ) from None

            except (
                EvaluationNotFoundError,
                ConversationNotFoundError
            ):

                raise HTTPException(
                    status_code=404,
                    detail="Conversation or NDR not found"
                ) from None

            except ConversationBusyError:

                raise HTTPException(
                    status_code=409,
                    detail="Conversation is busy. Please retry.",
                    headers={
                        "Retry-After": "1"
                    }
                ) from None

            except TMSRequestError as exc:

                status = getattr(
                    exc,
                    "status_code",
                    getattr(exc, "status", None)
                )

                if status in (401, 403):

                    raise HTTPException(
                        status_code=401,
                        detail="Invalid TMS credentials"
                    ) from None

                if status == 404:

                    raise HTTPException(
                        status_code=404,
                        detail="Shipment not found"
                    ) from None

                raise HTTPException(
                    status_code=502,
                    detail="TMS rejected the request"
                ) from None

            except (
                TMSRateLimitError,
                TMSUnavailableError
            ):

                raise HTTPException(
                    status_code=503,
                    detail="TMS temporarily unavailable"
                ) from None

            except (
                TMSProtocolError,
                EvaluationDataError
            ):

                raise HTTPException(
                    status_code=502,
                    detail="Invalid response from TMS"
                ) from None

            except CredentialEncryptionError:

                raise HTTPException(
                    status_code=503,
                    detail="Credential service unavailable"
                ) from None

            except Exception as exc:

                # Never log request bodies or raw exceptions.
                logger.error(
                    "Evaluation request failed: %s",
                    type(exc).__name__
                )

                raise HTTPException(
                    status_code=500,
                    detail="Internal server error"
                ) from None

        return safe_handler


router = APIRouter(
    prefix="/api/eval",
    tags=["Evaluation"],
    route_class=SafeEvaluationRoute
)


@router.post(
    "/conversations",
    response_model=StartConversationResponse
)
async def start_conversation(
    body: StartConversationRequest,
    service: EvaluationService = Depends(
        get_eval_service
    )
):

    result = await service.start_conversation(
        awb=body.awb,
        api_key=body.tms_api_key.get_secret_value()
    )

    return StartConversationResponse(
        conversation_id=result.conversation_id,
        messages=[
            AgentMessageResponse(text=text)
            for text in result.messages
        ]
    )


@router.post(
    "/conversations/{id}/messages",
    response_model=CustomerMessageResponse
)
async def send_message(
    id: UUID,
    body: CustomerMessageRequest,
    service: EvaluationService = Depends(
        get_eval_service
    )
):

    result = await service.send_message(
        conversation_id=id,
        text=body.text
    )

    return CustomerMessageResponse(
        messages=[
            AgentMessageResponse(text=text)
            for text in result.messages
        ]
    )