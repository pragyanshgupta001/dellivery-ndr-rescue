from uuid import uuid4

from app.core.access import (
    verify_ops_token,
    create_chat_token,
    verify_chat_token
)


def test_ops_token():

    assert verify_ops_token(
        "correct-token",
        "correct-token"
    )

    assert not verify_ops_token(
        "wrong-token",
        "correct-token"
    )

    assert not verify_ops_token("", "")


def test_valid_chat_token():

    conversation_id = uuid4()

    token = create_chat_token(
        conversation_id,
        "test-secret",
        ttl_seconds=100,
        now=1000
    )

    assert verify_chat_token(
        conversation_id,
        token,
        "test-secret",
        now=1050
    )


def test_expired_chat_token():

    conversation_id = uuid4()

    token = create_chat_token(
        conversation_id,
        "test-secret",
        ttl_seconds=100,
        now=1000
    )

    assert not verify_chat_token(
        conversation_id,
        token,
        "test-secret",
        now=1100
    )


def test_chat_token_wrong_conversation():

    conversation_id = uuid4()

    token = create_chat_token(
        conversation_id,
        "test-secret",
        ttl_seconds=100,
        now=1000
    )

    assert not verify_chat_token(
        uuid4(),
        token,
        "test-secret",
        now=1050
    )


def test_tampered_chat_token():

    conversation_id = uuid4()

    token = create_chat_token(
        conversation_id,
        "test-secret",
        ttl_seconds=100,
        now=1000
    )

    tampered = token + "abc"

    assert not verify_chat_token(
        conversation_id,
        tampered,
        "test-secret",
        now=1050
    )