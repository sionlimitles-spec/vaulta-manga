"""Symmetric encryption for stored provider keys (ElevenLabs BYOK).

Values are encrypted with Fernet (AES-128-CBC + HMAC) using VAULTA_SECRET_KEY.
The plaintext key is never returned once stored; callers only learn that a
key exists.
"""

from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache
from typing import Any, cast


class CryptoUnavailable(RuntimeError):
    """Raised when the cryptography package is not installed."""


class SecretCrypto:
    def __init__(self, secret_key: str) -> None:
        self._secret_key = secret_key

    def encrypt(self, plaintext: str) -> str:
        fernet = self._fernet()
        return cast("str", fernet.encrypt(plaintext.encode("utf-8")).decode("ascii"))

    def decrypt(self, ciphertext: str) -> str:
        fernet = self._fernet()
        return cast("str", fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8"))

    def _fernet(self) -> Any:
        try:
            from cryptography.fernet import Fernet
        except ImportError as exc:  # pragma: no cover - Termux local only
            raise CryptoUnavailable(
                "cryptography package is required for secret storage"
            ) from exc
        return Fernet(self._key_bytes())

    def _key_bytes(self) -> bytes:
        raw = self._secret_key.strip()
        if not raw:
            raise CryptoUnavailable("VAULTA_SECRET_KEY is not configured")
        try:
            decoded = base64.urlsafe_b64decode(raw.encode("ascii"))
            if len(decoded) == 32:
                return raw.encode("ascii")
        except (ValueError, TypeError):
            pass
        # Derive a valid Fernet key from an arbitrary passphrase.
        digest = hashlib.sha256(raw.encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


@lru_cache
def get_crypto() -> SecretCrypto:
    return SecretCrypto(os.environ.get("VAULTA_SECRET_KEY", ""))
