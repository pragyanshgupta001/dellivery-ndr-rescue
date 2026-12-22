import random

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def is_retryable(status_code: int) -> bool:

    return (
        status_code == 429
        or 500 <= status_code < 600
    )


def get_retry_delay(
    attempt: int,
    retry_after: str | None = None
) -> float:

    delay = min(8.0, 0.5 * (2 ** attempt))

    delay += random.uniform(0, 0.25)

    if retry_after:

        try:
            requested_delay = float(retry_after)

        except ValueError:

            try:
                retry_time = parsedate_to_datetime(
                    retry_after
                )

                requested_delay = (
                    retry_time
                    - datetime.now(timezone.utc)
                ).total_seconds()

            except (ValueError, TypeError, OverflowError):
                requested_delay = 0

        delay = max(delay, requested_delay)

    return max(0, delay)