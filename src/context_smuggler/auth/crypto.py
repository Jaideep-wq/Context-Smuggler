"""Authenticated encryption for persisted OAuth tokens."""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class TokenDecryptionError(RuntimeError):
    """Raised when ciphertext cannot be authenticated for its owner."""


@dataclass(frozen=True, slots=True)
class EncryptedToken:
    ciphertext: str
    nonce: str
    key_version: int


class TokenCipher:
    def __init__(self, encoded_key: str, *, key_version: int) -> None:
        try:
            key = base64.urlsafe_b64decode(encoded_key)
        except ValueError as error:
            raise ValueError("Token key must be URL-safe base64") from error
        if len(key) != 32:
            raise ValueError("Token key must decode to exactly 32 bytes")
        self._cipher = AESGCM(key)
        self.key_version = key_version

    def encrypt(self, token: str, *, user_id: str, connection_id: str) -> EncryptedToken:
        nonce = os.urandom(12)
        ciphertext = self._cipher.encrypt(
            nonce,
            token.encode(),
            self._associated_data(user_id, connection_id, self.key_version),
        )
        return EncryptedToken(
            ciphertext=base64.urlsafe_b64encode(ciphertext).decode(),
            nonce=base64.urlsafe_b64encode(nonce).decode(),
            key_version=self.key_version,
        )

    def decrypt(
        self,
        encrypted: EncryptedToken,
        *,
        user_id: str,
        connection_id: str,
    ) -> str:
        try:
            plaintext = self._cipher.decrypt(
                base64.urlsafe_b64decode(encrypted.nonce),
                base64.urlsafe_b64decode(encrypted.ciphertext),
                self._associated_data(user_id, connection_id, encrypted.key_version),
            )
        except (InvalidTag, ValueError) as error:
            raise TokenDecryptionError("OAuth token authentication failed") from error
        return plaintext.decode()

    @staticmethod
    def _associated_data(
        user_id: str,
        connection_id: str,
        key_version: int,
    ) -> bytes:
        return f"{user_id}|{connection_id}|{key_version}".encode()
