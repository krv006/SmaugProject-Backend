import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from tests.conftest import API, auth_header, create_user, login


@pytest.mark.parametrize("role", ["analyst", "viewer"])
def test_non_admin_cannot_manage_users(client: TestClient, admin_token: str, role: str) -> None:
    create_user(client, admin_token, f"{role}@smaug.uz", role)
    token = login(client, f"{role}@smaug.uz", "user-password-123")
    for method, path in [("get", "/users"), ("post", "/users"), ("get", "/groups"), ("post", "/groups")]:
        resp = client.request(method, f"{API}{path}", headers=auth_header(token), json={})
        assert resp.status_code == 403, (method, path)
        assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_create_and_list_users(client: TestClient, admin_token: str, db: Session) -> None:
    user = create_user(client, admin_token, "Analyst@Smaug.uz", "analyst")
    assert user["email"] == "analyst@smaug.uz"
    assert "password_hash" not in user

    users = client.get(f"{API}/users", headers=auth_header(admin_token)).json()
    assert {u["email"] for u in users} == {"admin@smaug.uz", "analyst@smaug.uz"}
    assert db.scalar(select(AuditLog).where(AuditLog.action == "user.created")) is not None


def test_duplicate_email(client: TestClient, admin_token: str) -> None:
    create_user(client, admin_token, "dup@smaug.uz", "viewer")
    resp = client.post(
        f"{API}/users",
        json={"email": "DUP@smaug.uz", "full_name": "x", "password": "user-password-123"},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"


def test_role_change_revokes_tokens(client: TestClient, admin_token: str, db: Session) -> None:
    user = create_user(client, admin_token, "role@smaug.uz", "viewer")
    token = login(client, "role@smaug.uz", "user-password-123")

    resp = client.patch(f"{API}/users/{user['id']}", json={"role": "analyst"}, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["role"] == "analyst"
    assert client.get(f"{API}/me", headers=auth_header(token)).status_code == 401
    log = db.scalar(select(AuditLog).where(AuditLog.action == "user.role_changed"))
    assert log is not None
    assert log.details == {"from": "viewer", "to": "analyst"}


def test_admin_password_reset(client: TestClient, admin_token: str) -> None:
    user = create_user(client, admin_token, "reset@smaug.uz", "viewer")
    resp = client.patch(
        f"{API}/users/{user['id']}", json={"password": "brand-new-pass-1"}, headers=auth_header(admin_token)
    )
    assert resp.status_code == 200
    assert (
        client.post(f"{API}/auth/login", json={"email": "reset@smaug.uz", "password": "user-password-123"}).status_code
        == 401
    )
    login(client, "reset@smaug.uz", "brand-new-pass-1")


def test_last_admin_protected(client: TestClient, admin_token: str) -> None:
    me = client.get(f"{API}/me", headers=auth_header(admin_token)).json()
    resp = client.patch(f"{API}/users/{me['id']}", json={"role": "viewer"}, headers=auth_header(admin_token))
    assert resp.status_code == 409
    resp = client.delete(f"{API}/users/{me['id']}", headers=auth_header(admin_token))
    assert resp.status_code == 409

    # Ikkinchi admin bo'lsa, birinchisini tushirish mumkin
    create_user(client, admin_token, "admin2@smaug.uz", "admin")
    resp = client.patch(f"{API}/users/{me['id']}", json={"role": "analyst"}, headers=auth_header(admin_token))
    assert resp.status_code == 200


def test_deactivate_user(client: TestClient, admin_token: str) -> None:
    user = create_user(client, admin_token, "bye@smaug.uz", "viewer")
    assert client.delete(f"{API}/users/{user['id']}", headers=auth_header(admin_token)).status_code == 204
    active = client.get(f"{API}/users", headers=auth_header(admin_token)).json()
    assert "bye@smaug.uz" not in {u["email"] for u in active}
    everyone = client.get(f"{API}/users?include_inactive=true", headers=auth_header(admin_token)).json()
    assert "bye@smaug.uz" in {u["email"] for u in everyone}


def test_user_not_found(client: TestClient, admin_token: str) -> None:
    resp = client.get(f"{API}/users/00000000-0000-0000-0000-000000000000", headers=auth_header(admin_token))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_groups_crud_and_members(client: TestClient, admin_token: str) -> None:
    h = auth_header(admin_token)
    user = create_user(client, admin_token, "member@smaug.uz", "analyst")

    group = client.post(f"{API}/groups", json={"name": "Moliya"}, headers=h).json()
    assert client.post(f"{API}/groups", json={"name": "moliya"}, headers=h).status_code == 409

    assert (
        client.post(f"{API}/groups/{group['id']}/members", json={"user_id": user["id"]}, headers=h).status_code == 204
    )
    assert (
        client.post(f"{API}/groups/{group['id']}/members", json={"user_id": user["id"]}, headers=h).status_code == 409
    )
    detail = client.get(f"{API}/groups/{group['id']}", headers=h).json()
    assert [m["email"] for m in detail["members"]] == ["member@smaug.uz"]

    resp = client.patch(f"{API}/groups/{group['id']}", json={"name": "Moliya bo'limi"}, headers=h)
    assert resp.json()["name"] == "Moliya bo'limi"

    assert client.delete(f"{API}/groups/{group['id']}/members/{user['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/groups/{group['id']}", headers=h).json()["members"] == []

    assert client.delete(f"{API}/groups/{group['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/groups", headers=h).json() == []
