import asyncio
import httpx
import pytest

from app.integrations.tms.client import TMSClient

from app.integrations.tms.exceptions import (
    TMSRequestError
)


class FakeRateLimiter:

    def __init__(self):
        self.calls = 0

    async def acquire(self, api_key):
        self.calls += 1


def create_client(handler, retries=3):

    return TMSClient(
        base_url="https://mock-tms.example",
        api_key="test-key",
        rate_limiter=FakeRateLimiter(),
        max_retries=retries,
        transport=httpx.MockTransport(handler)
    )

def test_get_shipment():

    def handler(request):

        assert request.headers["Authorization"] == (
            "Bearer test-key"
        )

        return httpx.Response(
            200,
            json={
                "awb": "TEST-AWB",
                "status": "ndr"
            }
        )

    async def run():

        async with create_client(handler) as tms:

            result = await tms.get_shipment(
                "TEST-AWB"
            )

            assert result["awb"] == "TEST-AWB"

    asyncio.run(run())

def test_retry_server_error():

    attempts = 0

    def handler(request):

        nonlocal attempts

        attempts += 1

        if attempts < 3:

            return httpx.Response(500)

        return httpx.Response(
            200,
            json={
                "awb": "TEST-AWB"
            }
        )

    async def run():

        async with create_client(handler) as tms:

            result = await tms.get_shipment(
                "TEST-AWB"
            )

            assert result["awb"] == "TEST-AWB"
            assert attempts == 3

            assert tms.rate_limiter.calls == 3

    asyncio.run(run())

def test_no_retry_on_bad_request():

    attempts = 0

    def handler(request):

        nonlocal attempts

        attempts += 1

        return httpx.Response(400)

    async def run():

        async with create_client(handler) as tms:

            with pytest.raises(TMSRequestError):

                await tms.get_shipment("TEST-AWB")

            assert attempts == 1

    asyncio.run(run())

def test_pagination():

    def handler(request):

        page = int(request.url.params["page"])

        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "ndr_id": f"NDR-{page}"
                    }
                ],
                "page": page,
                "per_page": 1,
                "total": 3,
                "next_page": (
                    page + 1 if page < 3 else None
                )
            }
        )

    async def run():

        async with create_client(handler) as tms:

            records = [
                record
                async for record in tms.iter_ndrs(
                    per_page=1
                )
            ]

            assert len(records) == 3

            assert [
                record["ndr_id"]
                for record in records
            ] == [
                "NDR-1",
                "NDR-2",
                "NDR-3"
            ]

    asyncio.run(run())

def test_idempotency_after_lost_response():

    received_keys = []
    executed_operations = set()

    def handler(request):

        key = request.headers["Idempotency-Key"]

        received_keys.append(key)

        if key not in executed_operations:

            # Simulate successful execution at TMS.
            executed_operations.add(key)

            # Simulate the response being lost.
            raise httpx.ReadTimeout(
                "Simulated lost response",
                request=request
            )

        # Simulate a deduplicated response.
        return httpx.Response(
            200,
            json={"status": "scheduled"}
        )

    async def run():

        async with create_client(handler) as tms:

            result = await tms.schedule_reattempt(
                awb="TEST-AWB",
                date="2026-12-23",
                slot="evening",
                note="Synthetic test confirmation",
                idempotency_key="test-operation-123"
            )

            assert result["status"] == "scheduled"

            assert len(received_keys) == 2

            assert len(set(received_keys)) == 1

            assert len(executed_operations) == 1

    asyncio.run(run())

def test_write_requires_idempotency_key():

    def handler(request):
        pytest.fail("An unsafe write was attempted")

    async def run():

        async with create_client(handler) as tms:

            with pytest.raises(ValueError):

                await tms.request(
                    "POST",
                    "/v1/shipments/TEST-AWB/rto",
                    json={
                        "reason": "Test"
                    }
                )

    asyncio.run(run())

def test_invalid_pincode_format():

    def handler(request):
        pytest.fail(
            "Invalid pincode should not reach TMS"
        )

    async def run():

        async with create_client(handler) as tms:

            result = await tms.check_pincode("11001")

            assert result["valid"] is False
            assert result["serviceable"] is False

    asyncio.run(run())

def test_unserviceable_pincode():

    def handler(request):

        return httpx.Response(
            200,
            json={
                "pincode": "202001",
                "valid": True,
                "serviceable": False
            }
        )

    async def run():

        async with create_client(handler) as tms:

            result = await tms.check_pincode("202001")

            assert result["valid"] is True
            assert result["serviceable"] is False

    asyncio.run(run())