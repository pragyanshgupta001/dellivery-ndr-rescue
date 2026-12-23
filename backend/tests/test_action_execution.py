import pytest
import httpx

from app.schemas.actions import ActionType

from app.services.action_executor import (
    send_tms_action
)


class FakeTMS:

    def __init__(self):

        self.requests = []

        self.processed_actions = {}

        self.reschedule_count = 0


    async def request(
        self,
        method,
        path,
        json,
        idempotency_key
    ):

        self.requests.append(idempotency_key)

        if idempotency_key in self.processed_actions:

            return self.processed_actions[
                idempotency_key
            ]

        self.reschedule_count += 1

        response = {
            "status": "success"
        }

        self.processed_actions[
            idempotency_key
        ] = response

        # Simulate a lost response after a successful write.

        raise httpx.ReadTimeout(
            "Response lost after write"
        )


@pytest.mark.asyncio
async def test_lost_response_does_not_reschedule_twice():

    tms = FakeTMS()

    payload = {
        "date": "2026-12-24",
        "slot": "morning"
    }

    key = "test-reschedule-key"

    with pytest.raises(httpx.ReadTimeout):

        await send_tms_action(
            tms=tms,
            awb="TEST-AWB-001",
            action_type=ActionType.REATTEMPT,
            payload=payload,
            idempotency_key=key
        )

    result = await send_tms_action(
        tms=tms,
        awb="TEST-AWB-001",
        action_type=ActionType.REATTEMPT,
        payload=payload,
        idempotency_key=key
    )

    assert result["status"] == "success"

    assert len(tms.requests) == 2

    assert tms.requests[0] == tms.requests[1]

    assert tms.reschedule_count == 1