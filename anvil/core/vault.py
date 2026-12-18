"""Encrypt and decrypt secrets (API keys, tokens, secret test data).

Secrets are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) from the
``cryptography`` package before they touch the database. The key lives only in the
``ANVIL_VAULT_KEY`` environment variable, never in the database, and plaintext
values are never sent back to the browser.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

MASK = "••••"


class VaultError(Exception):
    """Raised when a secret cannot be decrypted (wrong or rotated key)."""


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.ANVIL.get("VAULT_KEY", "")
    if not key:
        raise ImproperlyConfigured("ANVIL_VAULT_KEY is empty; secrets cannot be stored.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured(
            "ANVIL_VAULT_KEY is not a valid key. Generate one with `python scripts/bootstrap.py --print-vault-key`."
        ) from exc


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise VaultError(
            "A stored secret could not be decrypted. Was ANVIL_VAULT_KEY changed? Re-enter the secret in Settings."
        ) from exc


def last4(plaintext: str) -> str:
    return plaintext[-4:] if len(plaintext) >= 8 else ""


def masked(plaintext_last4: str) -> str:
    return f"{MASK}{plaintext_last4}" if plaintext_last4 else MASK
