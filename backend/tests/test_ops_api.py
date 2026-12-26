from uuid import uuid4

import pytest

from pydantic import SecretStr

from fastapi import FastAPI

from httpx import (
    AsyncClient,
    ASGITransport
)

from app.core.config import settings

from app.core.access import (
    create_chat_token
)

from app.api.ops_dependencies import (
    get_pilot_service
)

from app.api.routes.ops import (
    router as ops_router
)

from app.api.routes.chat import (
    router as chat_router
)


CONVERSATION_ID = uuid4()

OPS_TOKEN = "test-ops-token"

CHAT_SECRET = "test-chat-secret"


class FakeOpsService:

    async def get_metrics(self):

        return {
            "total_ndrs": 100,
            "contacted": 80,
            "resolved": 60,
            "rescued": 40,
            "rescued_pct": 50.0,
            "pending_actions": 5,
            "human_takeover": 10,
            "average_resolution_minutes": 20.0,
            "median_resolution_minutes": 15.0
        }

    async def get_chat(
        self,
        conversation_id
    ):

        return {
            "conversation_id": conversation_id,
            "brand": "Test Brand",

            "status": "ACTIVE",
            "language": "en",

            "human_takeover": False,
            "opted_out": False,

            "messages": []
        }


@pytest.fixture
def test_app(monkeypatch):

    monkeypatch.setattr(
        settings,
        "OPS_API_TOKEN",
        SecretStr(OPS_TOKEN)
    )

    monkeypatch.setattr(
        settings,
        "CHAT_TOKEN_SECRET",
        SecretStr(CHAT_SECRET)
    )

    app = FastAPI()

    app.include_router(ops_router)

    app.include_router(chat_router)

    app.dependency_overrides[
        get_pilot_service
    ] = lambda: FakeOpsService()

    return app


@pytest.mark.asyncio
async def test_ops_requires_authentication(
    test_app
):

    async with AsyncClient(
        transport=ASGITransport(
            app=test_app
        ),
        base_url="http://test"
    ) as client:

        response = await client.get(
            "/api/ops/metrics"
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_authenticated_metrics(
    test_app
):

    async with AsyncClient(
        transport=ASGITransport(
            app=test_app
        ),
        base_url="http://test",
        headers={
            "Authorization":
                f"Bearer {OPS_TOKEN}"
        }
    ) as client:

        response = await client.get(
            "/api/ops/metrics"
        )

    assert response.status_code == 200

    assert response.json()[
        "rescued_pct"
    ] == 50.0

    assert response.headers[
        "Cache-Control"
    ] == "no-store"


@pytest.mark.asyncio
async def test_invalid_pagination(
    test_app
):

    async with AsyncClient(
        transport=ASGITransport(
            app=test_app
        ),
        base_url="http://test",
        headers={
            "Authorization":
                f"Bearer {OPS_TOKEN}"
        }
    ) as client:

        response = await client.get(
            "/api/ops/ndrs?page=0"
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_requires_correct_token(
    test_app
):

    token = create_chat_token(
        conversation_id=uuid4(),
        secret=CHAT_SECRET,
        ttl_seconds=3600
    )

    async with AsyncClient(
        transport=ASGITransport(
            app=test_app
        ),
        base_url="http://test",
        headers={
            "Authorization":
                f"Bearer {token}"
        }
    ) as client:

        response = await client.get(
            f"/api/chat/{CONVERSATION_ID}"
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_authenticated_chat(
    test_app
):

    token = create_chat_token(
        conversation_id=CONVERSATION_ID,
        secret=CHAT_SECRET,
        ttl_seconds=3600
    )

    async with AsyncClient(
        transport=ASGITransport(
            app=test_app
        ),
        base_url="http://test",
        headers={
            "Authorization":
                f"Bearer {token}"
        }
    ) as client:

        response = await client.get(
            f"/api/chat/{CONVERSATION_ID}"
        )

    assert response.status_code == 200

    assert response.json()[
        "conversation_id"
    ] == str(CONVERSATION_ID)