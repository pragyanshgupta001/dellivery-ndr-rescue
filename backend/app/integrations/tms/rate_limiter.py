import asyncio
import hashlib
import time
import uuid

from redis.asyncio import Redis

from app.integrations.tms.exceptions import (
    TMSRateLimitError
)


RATE_LIMIT_SCRIPT = """
local now = redis.call('TIME')

local timestamp =
    tonumber(now[1]) * 1000
    + math.floor(tonumber(now[2]) / 1000)

local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])

redis.call(
    'ZREMRANGEBYSCORE',
    KEYS[1],
    '-inf',
    timestamp - window
)

local count = redis.call('ZCARD', KEYS[1])

if count < limit then

    redis.call(
        'ZADD',
        KEYS[1],
        timestamp,
        ARGV[3]
    )

    redis.call('PEXPIRE', KEYS[1], window + 1000)

    return 0
end

local oldest = redis.call(
    'ZRANGE', KEYS[1], 0, 0, 'WITHSCORES'
)

return math.max(
    1,
    tonumber(oldest[2]) + window - timestamp
)
"""


class RateLimiter:

    def __init__(
        self,
        redis_client: Redis,
        limit: int = 25,
        window_seconds: int = 60
    ):

        self.redis = redis_client
        self.limit = limit
        self.window_ms = window_seconds * 1000

    async def acquire(
        self,
        api_key: str,
        max_wait: float = 65
    ):

        key_hash = hashlib.sha256(
            api_key.encode()
        ).hexdigest()

        redis_key = f"tms:rate-limit:{key_hash}"

        deadline = time.monotonic() + max_wait

        while True:

            wait_ms = await self.redis.eval(
                RATE_LIMIT_SCRIPT,
                1,
                redis_key,
                self.window_ms,
                self.limit,
                uuid.uuid4().hex
            )

            if wait_ms == 0:
                return

            wait_seconds = wait_ms / 1000

            if time.monotonic() + wait_seconds > deadline:

                raise TMSRateLimitError(
                    "TMS rate limit wait exceeded"
                )

            await asyncio.sleep(
                wait_seconds + 0.01
            )