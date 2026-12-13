"""Manba parollari va SSH kalitlari uchun AES-256-GCM shifrlash.

Kalit .env'dagi ENCRYPTION_KEY (base64, 32 bayt). Yangi kalit:
    python -m app.core.crypto
"""

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings

_NONCE_SIZE = 12


class EncryptionKeyError(RuntimeError):
    pass


def generate_key() -> str:
    return base64.b64encode(AESGCM.generate_key(bit_length=256)).decode()


def _key() -> bytes:
    if not settings.ENCRYPTION_KEY:
        raise EncryptionKeyError("ENCRYPTION_KEY .env faylda berilmagan")
    key = base64.b64decode(settings.ENCRYPTION_KEY)
    if len(key) != 32:
        raise EncryptionKeyError("ENCRYPTION_KEY 32 baytli (base64) bo'lishi kerak")
    return key


def encrypt(plaintext: str) -> str:
    nonce = os.urandom(_NONCE_SIZE)
    data = AESGCM(_key()).encrypt(nonce, plaintext.encode(), None)
    return base64.b64encode(nonce + data).decode()


def decrypt(token: str) -> str:
    raw = base64.b64decode(token)
    return AESGCM(_key()).decrypt(raw[:_NONCE_SIZE], raw[_NONCE_SIZE:], None).decode()


if __name__ == "__main__":
    print(generate_key())
