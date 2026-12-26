import hashlib
import hmac
import time

from uuid import UUID


def verify_ops_token(
    supplied_token: str,
    expected_token: str
) -> bool:

    if not supplied_token or not expected_token:

        return False

    return hmac.compare_digest(
        supplied_token.encode(),
        expected_token.encode()
    )


def create_chat_token(
    conversation_id: UUID,
    secret: str,
    ttl_seconds: int,
    now: int | None = None
) -> str:

    if not secret:

        raise ValueError(
            "Chat signing secret is missing"
        )

    if not 0 < ttl_seconds <= 86400:

        raise ValueError(
            "Invalid token expiry"
        )

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    expires_at = current_time + ttl_seconds

    payload = (
        f"{conversation_id}.{expires_at}"
    )

    signature = hmac.new(
        secret.encode(),
        f"chat:v1:{payload}".encode(),
        hashlib.sha256
    ).hexdigest()

    return f"{payload}.{signature}"


def verify_chat_token(
    conversation_id: UUID,
    token: str,
    secret: str,
    now: int | None = None
) -> bool:

    if (
        not secret
        or not token
        or len(token) > 256
    ):

        return False

    try:

        stored_id, expiry, signature = (
            token.split(".")
        )

        expires_at = int(expiry)

    except ValueError:

        return False

    current_time = (
        int(time.time())
        if now is None
        else now
    )

    if (
        stored_id != str(conversation_id)
        or expires_at <= current_time
    ):

        return False

    payload = f"{stored_id}.{expiry}"

    expected_signature = hmac.new(
        secret.encode(),
        f"chat:v1:{payload}".encode(),
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(
        signature.encode(),
        expected_signature.encode()
    )