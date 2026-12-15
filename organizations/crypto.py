"""Encryption of the client secrets of identity providers (ADR-0005).

The key is `SSO_SECRET_KEY`, a Fernet key. A stored value is authenticated as well
as encrypted, so a changed value or another key is detected, never decrypted into
garbage.
"""

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class SecretDecryptionError(Exception):
    """A stored secret cannot be read: the key changed or the value was altered."""


def _fernet():
    key = getattr(settings, "SSO_SECRET_KEY", "")
    if not key:
        raise ImproperlyConfigured("SSO_SECRET_KEY is not set.")
    try:
        return Fernet(key)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("SSO_SECRET_KEY is not a valid Fernet key.") from exc


def encrypt_secret(plain):
    return _fernet().encrypt(plain.encode()).decode()


def decrypt_secret(token):
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise SecretDecryptionError("The stored secret cannot be decrypted.") from exc
