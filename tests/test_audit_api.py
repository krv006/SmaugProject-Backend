from fastapi.testclient import TestClient

from tests.conftest import API, auth_header, create_user, login


def _get(client: TestClient, token: str, **params: object) -> dict:
    resp = client.get(f"{API}/audit-log", params=params, headers=auth_header(token))
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_admin_reads_audit_log_newest_first(client: TestClient, admin_token: str) -> None:
    create_user(client, admin_token, "ali@smaug.uz", "analyst")

    body = _get(client, admin_token)

    assert [item["action"] for item in body["items"]] == ["user.created", "system.setup_completed"]
    assert body["total"] == 2
    assert body["items"][0]["user_email"] == "admin@smaug.uz"
    assert body["items"][0]["details"]["email"] == "ali@smaug.uz"


def test_filters_and_pagination(client: TestClient, admin_token: str) -> None:
    user = create_user(client, admin_token, "ali@smaug.uz", "analyst")
    login(client, "ali@smaug.uz", "user-password-123")
    client.post(f"{API}/auth/login", json={"email": "nobody@smaug.uz", "password": "whatever-123"})

    assert _get(client, admin_token, action="auth.login_success")["total"] == 1
    assert _get(client, admin_token, user_id=user["id"])["total"] == 1
    assert _get(client, admin_token, entity_type="user")["total"] == 1
    # Mavjud bo'lmagan email bilan urinish ham ko'rinadi
    failed = _get(client, admin_token, action="auth.login_failed")["items"]
    assert failed[0]["user_id"] is None

    page = _get(client, admin_token, limit=2, offset=2)
    assert (len(page["items"]), page["total"], page["limit"], page["offset"]) == (2, 4, 2, 2)


def test_date_range_respects_timezone(client: TestClient, admin_token: str) -> None:
    assert _get(client, admin_token, date_from="2000-01-01T00:00:00+05:00")["total"] == 1
    assert _get(client, admin_token, date_to="2000-01-01T00:00:00")["total"] == 0
    assert _get(client, admin_token, date_from="2999-01-01T00:00:00Z")["total"] == 0


def test_limit_is_bounded(client: TestClient, admin_token: str) -> None:
    resp = client.get(f"{API}/audit-log?limit=1000", headers=auth_header(admin_token))
    assert resp.status_code == 422


def test_only_admin_can_read(client: TestClient, admin_token: str) -> None:
    create_user(client, admin_token, "ali@smaug.uz", "analyst")
    token = login(client, "ali@smaug.uz", "user-password-123")

    assert client.get(f"{API}/audit-log", headers=auth_header(token)).status_code == 403
    assert client.get(f"{API}/audit-log").status_code == 401
