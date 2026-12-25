from uuid import UUID

from cryptography.fernet import (
    Fernet,
    InvalidToken
)


class CredentialEncryptionError(Exception):
    pass


class CredentialCipher:

    def __init__(self, encryption_key: str):

        try:
            self.cipher = Fernet(
                encryption_key.encode()
            )

        except (ValueError, TypeError):
            raise CredentialEncryptionError(
                "Invalid credential encryption configuration"
            ) from None

    def encrypt(
        self,
        conversation_id: UUID,
        api_key: str
    ) -> str:

        payload = (
            f"{conversation_id}:{api_key}"
        ).encode()

        return self.cipher.encrypt(
            payload
        ).decode()

    def decrypt(
        self,
        conversation_id: UUID,
        encrypted_api_key: str
    ) -> str:

        try:

            payload = self.cipher.decrypt(
                encrypted_api_key.encode()
            ).decode()

        except (InvalidToken, UnicodeDecodeError):

            raise CredentialEncryptionError(
                "Unable to decrypt credential"
            ) from None

        stored_id, separator, api_key = (
            payload.partition(":")
        )

        if (
            not separator
            or stored_id != str(conversation_id)
            or not api_key
        ):

            raise CredentialEncryptionError(
                "Credential does not belong to conversation"
            )

        return api_key