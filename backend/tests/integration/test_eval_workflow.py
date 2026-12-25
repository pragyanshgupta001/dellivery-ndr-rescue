import os

from uuid import uuid4, UUID

from datetime import datetime, timezone

import httpx
import pytest

from fastapi import FastAPI
from cryptography.fernet import Fernet

from sqlalchemy.engine import make_url

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker
)

from app.api.dependencies import get_eval_service
from app.api.routes.evaluation import router

from app.core.config import settings
from app.core.encryption import CredentialCipher

from app.database.base import Base
from app.database.models import (
    EvalCredential
)

from app.integrations.tms.client import TMSClient

from app.services.evaluation_service import (
    EvaluationService
)


class FakeRateLimiter:

    async def acquire(self, api_key):
        pass


@pytest.mark.asyncio
async def test_complete_eval_opt_out_workflow():

    database_url = os.getenv(
        "TEST_DATABASE_URL"
    )

    if not database_url:

        pytest.skip(
            "TEST_DATABASE_URL not configured"
        )

    test_url = make_url(database_url)

    main_url = make_url(
        settings.DATABASE_URL.get_secret_value()
    )

    assert test_url.database.endswith("_test")
    assert test_url.database != main_url.database

    engine = create_async_engine(
        database_url,
        hide_parameters=True
    )

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False
    )

    try:

        async with engine.begin() as connection:

            await connection.run_sync(
                Base.metadata.create_all
            )

        suffix = uuid4().hex[:10]

        awb = f"DLVTEST{suffix}"

        api_key = f"tms_test_{suffix}"

        now = datetime.now(
            timezone.utc
        ).isoformat()

        ndr = {
            "ndr_id": f"NDRTEST{suffix}",
            "awb": awb,
            "brand": "Test Brand",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "courier_remark": "Customer unavailable",
            "attempt_no": 1,
            "attempted_at": now,
            "payment_mode": "COD",
            "cod_amount": 499,
            "customer": {
                "name": "Test Customer",
                "phone": "9000000000",
                "preferred_language": "en"
            },
            "address": {
                "line1": "Test Address",
                "city": "Delhi",
                "pincode": "110001"
            },
            "items": [
                {
                    "sku": "TESTSKU",
                    "name": "Test Product",
                    "qty": 1
                }
            ]
        }

        shipment = {
            "awb": awb,
            "brand": "Test Brand",
            "status": "NDR",
            "payment_mode": "COD",
            "cod_amount": 499,
            "address": ndr["address"],
            "next_attempt": None,
            "opted_out": False,
            "timeline": [
                {
                    "at": now,
                    "event": "DELIVERY_FAILED",
                    "detail": "CUSTOMER_NOT_REACHABLE"
                }
            ]
        }

        applied_keys = set()

        post_attempts = []

        def mock_tms_handler(request):

            assert (
                request.headers["Authorization"]
                == f"Bearer {api_key}"
            )

            path = request.url.path

            if (
                request.method == "GET"
                and path == "/v1/ndr"
            ):

                assert request.url.params["awb"] == awb

                return httpx.Response(
                    200,
                    json={
                        "data": [ndr],
                        "page": 1,
                        "per_page": 50,
                        "total": 1,
                        "next_page": None
                    }
                )

            if (
                request.method == "GET"
                and path == f"/v1/shipments/{awb}"
            ):

                return httpx.Response(
                    200,
                    json=shipment
                )

            if (
                request.method == "POST"
                and path == f"/v1/shipments/{awb}/opt-out"
            ):

                key = request.headers[
                    "Idempotency-Key"
                ]

                post_attempts.append(key)

                if key not in applied_keys:

                    applied_keys.add(key)

                    shipment["opted_out"] = True

                    # Write succeeded, but response was lost.
                    raise httpx.ReadTimeout(
                        "Simulated lost response",
                        request=request
                    )

                # Same idempotency key:
                # return success without applying again.
                return httpx.Response(
                    200,
                    json=shipment
                )

            raise AssertionError(
                "Unexpected TMS request"
            )

        def tms_factory(key):

            return TMSClient(
                base_url="https://mock-tms.test",
                api_key=key,
                rate_limiter=FakeRateLimiter(),
                max_retries=2,
                transport=httpx.MockTransport(
                    mock_tms_handler
                )
            )

        cipher = CredentialCipher(
            Fernet.generate_key().decode()
        )

        service = EvaluationService(
            session_factory=session_factory,
            tms_factory=tms_factory,
            cipher=cipher,
            customer_hash_secret="test-secret"
        )

        app = FastAPI()

        app.include_router(router)

        app.dependency_overrides[
            get_eval_service
        ] = lambda: service

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test"
        ) as client:

            # Start conversation using the evaluator key.
            response = await client.post(
                "/api/eval/conversations",
                json={
                    "awb": awb,
                    "tms_api_key": api_key
                }
            )

            assert response.status_code == 200, response.text

            result = response.json()

            conversation_id = result[
                "conversation_id"
            ]

            assert len(result["messages"]) == 1

            # Confirm credential was encrypted at rest.
            async with session_factory() as session:

                credential = await session.get(
                    EvalCredential,
                    UUID(conversation_id)
                )

                assert credential is not None

                assert api_key not in (
                    credential.encrypted_api_key
                )

            # Rebuild the service to simulate a new request
            # or a fresh application instance.
            service = EvaluationService(
                session_factory=session_factory,
                tms_factory=tms_factory,
                cipher=cipher,
                customer_hash_secret="test-secret"
            )

            # Later request contains only customer text.
            response = await client.post(
                f"/api/eval/conversations/"
                f"{conversation_id}/messages",
                json={
                    "text": "STOP"
                }
            )

            assert response.status_code == 200, response.text

            assert shipment["opted_out"] is True

            assert len(applied_keys) == 1

            assert len(post_attempts) == 2

            assert post_attempts[0] == post_attempts[1]

            assert len(
                response.json()["messages"]
            ) == 1

            # Customer sends another message after opt-out.
            response = await client.post(
                f"/api/eval/conversations/"
                f"{conversation_id}/messages",
                json={
                    "text": "Hello"
                }
            )

            assert response.status_code == 200

            assert response.json() == {
                "messages": []
            }

            # No additional write-back.
            assert len(post_attempts) == 2

    finally:

        await engine.dispose()