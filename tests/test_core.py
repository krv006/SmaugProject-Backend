import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from app.core import crypto
from app.core.security import create_token, decode_token, hash_password, verify_password
from tests.conftest import API


def test_health(client: TestClient) -> None:
    resp = client.get(f"{API}/health")
    assert resp.status_code == 200
    assert resp.json()["checks"] == {"database": "ok", "redis": "disabled", "worker": "disabled"}


def test_security_headers(client: TestClient) -> None:
    resp = client.get(f"{API}/health")
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]
    # Swagger ishlashi uchun /docs'da qat'iy CSP yo'q
    assert "Content-Security-Policy" not in client.get("/docs").headers


def test_not_found_route_uses_error_format(client: TestClient) -> None:
    resp = client.get(f"{API}/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_password_hashing() -> None:
    hashed = hash_password("my-secret-pass")
    assert hashed.startswith("$argon2id$")
    assert verify_password("my-secret-pass", hashed)
    assert not verify_password("other", hashed)
    assert not verify_password("x", "not-a-hash")


def test_token_types_not_interchangeable() -> None:
    import uuid

    uid = uuid.uuid4()
    access = create_token(uid, "access", 0)
    assert decode_token(access, "access")["sub"] == str(uid)
    assert decode_token(access, "refresh") is None
    assert decode_token(access + "x", "access") is None


def test_encryption_roundtrip() -> None:
    secret = "db-parol-123!"
    token = crypto.encrypt(secret)
    assert token != secret
    assert crypto.decrypt(token) == secret
    assert crypto.encrypt(secret) != token  # har safar yangi nonce

    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    with pytest.raises((InvalidTag, ValueError)):
        crypto.decrypt(tampered)
