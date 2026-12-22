import asyncio
import httpx

from urllib.parse import quote
from redis.exceptions import RedisError

from app.integrations.tms.exceptions import (
    TMSRequestError,
    TMSUnavailableError,
    TMSProtocolError,
    TMSRateLimitError
)

from app.integrations.tms.rate_limiter import RateLimiter

from app.integrations.tms.retry import (
    is_retryable,
    get_retry_delay
)


class TMSClient:

    def __init__(
        self,
        base_url: str,
        api_key: str,
        rate_limiter: RateLimiter,
        max_retries: int = 3,
        transport=None
    ):

        self.api_key = api_key
        self.rate_limiter = rate_limiter
        self.max_retries = max_retries

        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json"
            },
            timeout=10.0,
            transport=transport
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        params=None,
        json=None,
        idempotency_key: str | None = None
    ):

        method = method.upper()

        headers = {}

        # Every shipment write requires an idempotency key.
        if method != "GET":

            if not idempotency_key:
                raise ValueError(
                    "Write requests require an idempotency key"
                )

            headers["Idempotency-Key"] = idempotency_key

        for attempt in range(self.max_retries + 1):

            # Every attempt, including retries, consumes capacity.
            try:
                await self.rate_limiter.acquire(self.api_key)

            except RedisError:
                raise TMSUnavailableError(
                    "Rate limiter is unavailable"
                ) from None

            try:
                response = await self.client.request(
                    method=method,
                    url=path,
                    params=params,
                    json=json,
                    headers=headers
                )

            except httpx.TransportError:

                if attempt == self.max_retries:
                    raise TMSUnavailableError(
                        "TMS communication failed after retries"
                    ) from None

                await asyncio.sleep(
                    get_retry_delay(attempt)
                )

                continue

            if response.is_success:

                if not response.content:
                    return None

                try:
                    return response.json()

                except ValueError:
                    raise TMSProtocolError(
                        "TMS returned invalid JSON"
                    ) from None

            status = response.status_code

            if not is_retryable(status):
                raise TMSRequestError(status)

            if attempt == self.max_retries:
                raise TMSUnavailableError(
                    f"TMS unavailable after retries: {status}"
                )

            delay = get_retry_delay(
                attempt,
                response.headers.get("Retry-After")
            )

            if delay > 60:
                raise TMSRateLimitError(
                    "TMS requested an extended retry delay"
                )

            await asyncio.sleep(delay)

    async def get_shipment(self, awb: str):

        awb = quote(awb, safe="")

        return await self.request(
            "GET",
            f"/v1/shipments/{awb}"
        )

    async def get_ndr_page(
        self,
        status: str | None = "open",
        page: int = 1,
        per_page: int = 50,
        awb: str | None = None
    ):

        params = {
            "page": page,
            "per_page": per_page
        }

        if status:
            params["status"] = status

        if awb:
            params["awb"] = awb

        return await self.request(
            "GET",
            "/v1/ndr",
            params=params
        )

    @staticmethod
    def extract_ndr_records(response: dict) -> list:

        if not isinstance(response, dict):
            raise TMSProtocolError(
                "Unexpected NDR response"
            )

        records = response.get("data")

        if not isinstance(records, list):
            raise TMSProtocolError(
                "NDR data field is missing or invalid"
            )

        return records

    async def iter_ndrs(
        self,
        status: str = "open",
        per_page: int = 50
    ):

        page = 1
        visited_pages = set()

        while page is not None:

            if page in visited_pages:
                raise TMSProtocolError(
                    "Repeated pagination page"
                )

            visited_pages.add(page)

            response = await self.get_ndr_page(
                status=status,
                page=page,
                per_page=per_page
            )

            records = self.extract_ndr_records(response)

            for record in records:
                yield record

            if "next_page" not in response:
                raise TMSProtocolError(
                    "Missing next_page field"
                )

            next_page = response["next_page"]

            if next_page is None:
                break

            if (
                not isinstance(next_page, int)
                or isinstance(next_page, bool)
                or next_page <= page
            ):
                raise TMSProtocolError(
                    "Invalid next_page value"
                )

            page = next_page

    async def get_ndr_by_awb(self, awb: str):

        response = await self.get_ndr_page(
            status="open",
            awb=awb
        )

        return self.extract_ndr_records(response)

    async def check_pincode(self, pincode: str):

        if (
            len(pincode) != 6
            or not pincode.isascii()
            or not pincode.isdigit()
        ):
            return {
                "pincode": pincode,
                "valid": False,
                "serviceable": False
            }

        response = await self.request(
            "GET",
            f"/v1/pincodes/{pincode}"
        )

        if (
            not isinstance(response, dict)
            or not isinstance(response.get("valid"), bool)
            or not isinstance(
                response.get("serviceable"), bool
            )
        ):
            raise TMSProtocolError(
                "Invalid pincode response"
            )

        return response

    async def schedule_reattempt(
        self,
        awb: str,
        date: str,
        slot: str,
        note: str,
        idempotency_key: str
    ):

        awb = quote(awb, safe="")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/reattempt",
            json={
                "date": date,
                "slot": slot,
                "note": note
            },
            idempotency_key=idempotency_key
        )

    async def update_address(
        self,
        awb: str,
        line1: str,
        landmark: str,
        city: str,
        pincode: str,
        idempotency_key: str
    ):

        awb = quote(awb, safe="")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/address",
            json={
                "line1": line1,
                "landmark": landmark,
                "city": city,
                "pincode": pincode
            },
            idempotency_key=idempotency_key
        )

    async def switch_to_prepaid(
        self,
        awb: str,
        idempotency_key: str
    ):

        awb = quote(awb, safe="")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/payment-mode",
            json={
                "mode": "prepaid"
            },
            idempotency_key=idempotency_key
        )

    async def confirm_rto(
        self,
        awb: str,
        reason: str,
        idempotency_key: str
    ):

        awb = quote(awb, safe="")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/rto",
            json={
                "reason": reason
            },
            idempotency_key=idempotency_key
        )

    async def opt_out(
        self,
        awb: str,
        idempotency_key: str
    ):

        awb = quote(awb, safe="")

        return await self.request(
            "POST",
            f"/v1/shipments/{awb}/opt-out",
            json={},
            idempotency_key=idempotency_key
        )