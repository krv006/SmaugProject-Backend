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


def test_cookie_samesite_none_requires_secure() -> None:
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError, match="COOKIE_SAMESITE"):
        Settings(COOKIE_SAMESITE="none", COOKIE_SECURE=False)
    assert Settings(COOKIE_SAMESITE="none", COOKIE_SECURE=True).COOKIE_SAMESITE == "none"


def test_cors_preflight(monkeypatch: pytest.MonkeyPatch) -> None:
    """Frontend boshqa saytda: faqat ro'yxatdagi origin'ga ruxsat."""
    from app.core.config import settings
    from app.main import create_app

    front = "https://front.example.app"
    monkeypatch.setattr(settings, "CORS_ORIGINS", [front])
    with TestClient(create_app()) as c:
        pre = c.options(f"{API}/auth/login", headers={"Origin": front, "Access-Control-Request-Method": "POST"})
        assert pre.status_code == 200
        assert pre.headers["access-control-allow-origin"] == front
        assert pre.headers["access-control-allow-credentials"] == "true"

        other = c.options(
            f"{API}/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
        )
        assert other.status_code == 400


def test_cross_site_cookies(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "COOKIE_SAMESITE", "none")
    monkeypatch.setattr(settings, "COOKIE_SECURE", True)
    resp = client.post(
        f"{API}/setup",
        json={"organization_name": "S", "email": "a@s.uz", "full_name": "A", "password": "long-password-1"},
    )
    assert resp.status_code == 201
    cookies = resp.headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert all("SameSite=none" in h and "Secure" in h and "Partitioned" in h for h in cookies)

    # Chiqishda ham xuddi shu atributlar bilan o'chiriladi (aks holda Partitioned cookie qoladi)
    token = resp.json()["access_token"]
    out = client.post(f"{API}/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 204
    deleted = out.headers.get_list("set-cookie")
    assert len(deleted) == 2
    assert all("Partitioned" in h and "Max-Age=0" in h for h in deleted)
