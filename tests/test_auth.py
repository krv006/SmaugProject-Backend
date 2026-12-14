from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.collections.models import Collection
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, API, auth_header, create_user, login


def test_setup_flow(client: TestClient, db: Session) -> None:
    assert client.get(f"{API}/setup/status").json() == {"needs_setup": True}

    resp = client.post(
        f"{API}/setup",
        json={
            "organization_name": "Smaug",
            "email": "Boss@Smaug.uz",
            "full_name": "Boss",
            "password": "long-password-1",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["role"] == "admin"
    assert body["user"]["email"] == "boss@smaug.uz"  # email kichik harfga o'tadi
    assert "access_token" in resp.cookies
    assert "refresh_token" in resp.cookies
    # Standart (frontend shu domenda): SameSite=strict, Partitioned yo'q
    assert all("SameSite=strict" in h and "Partitioned" not in h for h in resp.headers.get_list("set-cookie"))

    assert client.get(f"{API}/setup/status").json() == {"needs_setup": False}
    # Shaxsiy kolleksiya yaratilgan
    assert db.scalar(select(Collection).where(Collection.is_personal.is_(True))) is not None


def test_setup_only_once(client: TestClient, admin_token: str) -> None:
    resp = client.post(
        f"{API}/setup",
        json={"organization_name": "X", "email": "x@smaug.uz", "full_name": "X", "password": "long-password-1"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_setup_rejects_short_password(client: TestClient) -> None:
    resp = client.post(
        f"{API}/setup",
        json={"organization_name": "X", "email": "x@smaug.uz", "full_name": "X", "password": "short"},
    )
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["errors"][0]["loc"][-1] == "password"


def test_login_success_and_me(client: TestClient, admin_token: str) -> None:
    resp = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL.upper(), "password": ADMIN_PASSWORD})
    assert resp.status_code == 200
    # Cookie bilan
    me = client.get(f"{API}/me")
    assert me.status_code == 200
    assert me.json()["email"] == ADMIN_EMAIL
    assert me.json()["last_login_at"] is not None
    # Bearer header bilan
    client.cookies.clear()
    assert client.get(f"{API}/me", headers=auth_header(resp.json()["access_token"])).status_code == 200


def test_login_wrong_password(client: TestClient, admin_token: str, db: Session) -> None:
    resp = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong-password"})
    assert resp.status_code == 401
    assert resp.json() == {"error": {"code": "AUTH_INVALID", "message": "Email yoki parol noto'g'ri", "details": {}}}
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.login_failed")) is not None


def test_login_unknown_user_same_error(client: TestClient, admin_token: str) -> None:
    resp = client.post(f"{API}/auth/login", json={"email": "nobody@smaug.uz", "password": "whatever-123"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_INVALID"


def test_login_rate_limit(client: TestClient, admin_token: str) -> None:
    for _ in range(5):
        assert client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": "bad"}).status_code == 401
    resp = client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "RATE_LIMITED"
    assert int(resp.headers["Retry-After"]) > 0


def test_login_rate_limit_ignores_client_ip_headers(client: TestClient, admin_token: str, db: Session) -> None:
    # Mijoz yuborgan header'lar bilan limitni aylanib o'tib yoki audit IP'sini soxtalashtirib bo'lmaydi
    for i in range(5):
        client.post(
            f"{API}/auth/login",
            json={"email": ADMIN_EMAIL, "password": "bad"},
            headers={"X-Real-IP": f"10.0.0.{i}", "X-Forwarded-For": f"10.0.1.{i}"},
        )
    resp = client.post(
        f"{API}/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        headers={"X-Real-IP": "10.0.0.99"},
    )
    assert resp.status_code == 429
    ips = db.scalars(select(AuditLog.ip).where(AuditLog.action == "auth.login_failed")).all()
    assert set(ips) == {"testclient"}


def test_unauthenticated_request(client: TestClient) -> None:
    resp = client.get(f"{API}/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_INVALID"
    assert client.get(f"{API}/me", headers=auth_header("garbage")).status_code == 401


def test_refresh_and_logout(client: TestClient, admin_token: str) -> None:
    client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    resp = client.post(f"{API}/auth/refresh")
    assert resp.status_code == 200
    new_access = resp.json()["access_token"]

    assert client.post(f"{API}/auth/logout").status_code == 204
    # Logout'dan keyin eski tokenlar bekor
    client.cookies.clear()
    assert client.get(f"{API}/me", headers=auth_header(new_access)).status_code == 401
    assert client.get(f"{API}/me", headers=auth_header(admin_token)).status_code == 401


def test_refresh_requires_refresh_token(client: TestClient, admin_token: str) -> None:
    # access token refresh sifatida qabul qilinmaydi
    client.cookies.set("refresh_token", admin_token)
    assert client.post(f"{API}/auth/refresh").status_code == 401


def test_update_me(client: TestClient, admin_token: str) -> None:
    resp = client.patch(f"{API}/me", json={"locale": "ru", "full_name": "Yangi Ism"}, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["locale"] == "ru"
    assert resp.json()["full_name"] == "Yangi Ism"
    # Rolni o'zi o'zgartira olmaydi: maydon e'tiborga olinmaydi
    resp = client.patch(f"{API}/me", json={"role": "viewer"}, headers=auth_header(admin_token))
    assert resp.json()["role"] == "admin"


def test_inactive_user_cannot_login(client: TestClient, admin_token: str) -> None:
    user = create_user(client, admin_token, "ali@smaug.uz", "analyst")
    client.delete(f"{API}/users/{user['id']}", headers=auth_header(admin_token))
    resp = client.post(f"{API}/auth/login", json={"email": "ali@smaug.uz", "password": "user-password-123"})
    assert resp.status_code == 401


def test_login_helper_works(client: TestClient, admin_token: str) -> None:
    create_user(client, admin_token, "vali@smaug.uz", "viewer")
    token = login(client, "vali@smaug.uz", "user-password-123")
    assert client.get(f"{API}/me", headers=auth_header(token)).json()["role"] == "viewer"
