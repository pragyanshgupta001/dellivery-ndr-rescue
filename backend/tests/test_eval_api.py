from uuid import uuid4
from types import SimpleNamespace

import pytest

from fastapi import FastAPI

from httpx import (
    AsyncClient,
    ASGITransport
)

from app.api.dependencies import get_eval_service

from app.api.routes.evaluation import router

from app.services.evaluation_service import (
    EvaluationNotFoundError
)


CONVERSATION_ID = uuid4()


class FakeEvaluationService:

    def __init__(self):

        self.started_with = None
        self.received_message = None
        self.action_completed = False

    async def start_conversation(
        self,
        awb,
        api_key
    ):

        self.started_with = (
            awb,
            api_key
        )

        return SimpleNamespace(
            conversation_id=CONVERSATION_ID,
            messages=[
                "When are you available for delivery?"
            ]
        )

    async def send_message(
        self,
        conversation_id,
        text
    ):

        if conversation_id != CONVERSATION_ID:

            raise EvaluationNotFoundError(
                "Conversation not found"
            )

        self.received_message = text

        # Simulate completion of synchronous action.
        self.action_completed = True

        return SimpleNamespace(
            conversation_id=conversation_id,
            messages=[
                "Your delivery has been rescheduled."
            ]
        )


def create_test_app(service):

    app = FastAPI()

    app.include_router(router)

    app.dependency_overrides[
        get_eval_service
    ] = lambda: service

    return app


@pytest.mark.asyncio
async def test_eval_start_conversation():

    service = FakeEvaluationService()

    app = create_test_app(service)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:

        response = await client.post(
            "/api/eval/conversations",
            json={
                "awb": "DLVTEST001",
                "tms_api_key": "test_key"
            }
        )

    assert response.status_code == 200

    assert response.json() == {
        "conversation_id": str(CONVERSATION_ID),
        "messages": [
            {
                "text": "When are you available for delivery?"
            }
        ]
    }

    assert service.started_with == (
        "DLVTEST001",
        "test_key"
    )


@pytest.mark.asyncio
async def test_eval_send_message():

    service = FakeEvaluationService()

    app = create_test_app(service)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:

        response = await client.post(
            f"/api/eval/conversations/"
            f"{CONVERSATION_ID}/messages",
            json={
                "text": "Yes"
            }
        )

    assert response.status_code == 200

    assert response.json() == {
        "messages": [
            {
                "text": "Your delivery has been rescheduled."
            }
        ]
    }

    assert service.received_message == "Yes"

    assert service.action_completed is True


@pytest.mark.asyncio
async def test_eval_invalid_request():

    service = FakeEvaluationService()

    app = create_test_app(service)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:

        response = await client.post(
            "/api/eval/conversations",
            json={
                "awb": "",
                "tms_api_key": "private_test_key"
            }
        )

    assert response.status_code == 422

    assert "private_test_key" not in response.text

    assert service.started_with is None


@pytest.mark.asyncio
async def test_eval_conversation_not_found():

    service = FakeEvaluationService()

    app = create_test_app(service)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:

        response = await client.post(
            f"/api/eval/conversations/"
            f"{uuid4()}/messages",
            json={
                "text": "Hello"
            }
        )

    assert response.status_code == 404