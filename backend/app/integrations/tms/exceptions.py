class TMSError(Exception):
    """Base exception for TMS integration errors."""


class TMSRequestError(TMSError):

    def __init__(self, status_code: int):

        self.status_code = status_code

        super().__init__(
            f"TMS request failed with status {status_code}"
        )


class TMSUnavailableError(TMSError):
    """TMS is temporarily unavailable."""


class TMSProtocolError(TMSError):
    """Unexpected TMS response format."""


class TMSRateLimitError(TMSError):
    """Rate limit could not be acquired in time."""