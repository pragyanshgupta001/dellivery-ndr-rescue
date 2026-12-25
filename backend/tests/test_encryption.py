from uuid import uuid4

import pytest

from cryptography.fernet import Fernet

from app.core.encryption import (
    CredentialCipher,
    CredentialEncryptionError
)


def test_encrypt_and_decrypt_api_key():

    cipher = CredentialCipher(
        Fernet.generate_key().decode()
    )

    conversation_id = uuid4()
    api_key = "test_tms_secret_key"

    encrypted = cipher.encrypt(
        conversation_id,
        api_key
    )

    assert encrypted != api_key
    assert api_key not in encrypted

    decrypted = cipher.decrypt(
        conversation_id,
        encrypted
    )

    assert decrypted == api_key


def test_wrong_conversation_cannot_decrypt():

    cipher = CredentialCipher(
        Fernet.generate_key().decode()
    )

    encrypted = cipher.encrypt(
        uuid4(),
        "test_tms_secret_key"
    )

    with pytest.raises(
        CredentialEncryptionError
    ):

        cipher.decrypt(
            uuid4(),
            encrypted
        )


def test_invalid_encrypted_credential():

    cipher = CredentialCipher(
        Fernet.generate_key().decode()
    )

    with pytest.raises(
        CredentialEncryptionError
    ):

        cipher.decrypt(
            uuid4(),
            "invalid-encrypted-token"
        )