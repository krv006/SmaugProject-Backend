"""Ma'lumot manbalari: SQLite fayl tashqi baza o'rnida (drayver URL'i almashtiriladi)."""

import json
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, select, text
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.core.crypto import decrypt
from app.datasources import drivers
from app.datasources.models import DataSource, SourceEngine
from tests.conftest import API, auth_header, create_user, login

SOURCE_BODY = {
    "name": "Savdo bazasi",
    "engine": "postgres",
    "host": "db.local",
    "database": "sales",
    "username": "reader",
    "password": "secret-pass",
}


@pytest.fixture()
def source_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    path = tmp_path / "source.db"
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE customers (id INTEGER PRIMARY KEY, name VARCHAR(100), city VARCHAR(50), "
                "joined DATE, active BOOLEAN)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), "
                "amount NUMERIC(12, 2), ordered_at DATETIME, payload BLOB)"
            )
        )
        conn.execute(text("CREATE VIEW big_orders AS SELECT * FROM orders WHERE amount > 100"))
        for i in range(1, 6):
            conn.execute(
                text("INSERT INTO customers VALUES (:i, :n, :c, '2024-01-0' || :i, :a)"),
                {"i": i, "n": f"Mijoz {i}", "c": "Toshkent" if i % 2 else "Samarqand", "a": i % 2},
            )
            conn.execute(
                text("INSERT INTO orders VALUES (:i, :i, :amt, '2024-02-01 10:00:00', NULL)"),
                {"i": i, "amt": i * 50},
            )
    engine.dispose()

    def fake_build_url(p: drivers.ConnParams) -> tuple[URL, dict[str, Any]]:
        if p.host == "unreachable":
            return URL.create("sqlite", database=str(tmp_path / "missing" / "x.db")), {}
        return URL.create("sqlite", database=str(path)), {}

    monkeypatch.setattr(drivers, "build_url", fake_build_url)
    yield path
    for ds_id in list(drivers._engines):
        drivers.dispose_engine(ds_id)


def create_source(client: TestClient, token: str, **overrides: Any) -> dict[str, Any]:
    resp = client.post(f"{API}/data-sources", json={**SOURCE_BODY, **overrides}, headers=auth_header(token))
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_syncs_schema(client: TestClient, admin_token: str, source_db: Path, db: Session) -> None:
    ds = create_source(client, admin_token)
    assert ds["has_password"] is True
    assert "password" not in ds and "secret_encrypted" not in ds
    assert ds["check"]["read_only"] is True
    assert ds["options"]["timeout_seconds"] == 60

    job = client.get(f"{API}/jobs/{ds['sync_job_id']}", headers=auth_header(admin_token)).json()
    assert job["status"] == "success", job
    assert job["result"]["tables"] == 3

    stored = db.get(DataSource, uuid.UUID(ds["id"]))
    assert stored is not None and stored.secret_encrypted
    assert "secret-pass" not in stored.secret_encrypted
    assert json.loads(decrypt(stored.secret_encrypted)) == {"password": "secret-pass"}

    tree = client.get(f"{API}/data-sources/{ds['id']}/schema", headers=auth_header(admin_token)).json()
    assert tree["sync_status"] == "ok"
    tables = {t["name"]: t for s in tree["schemas"] for t in s["tables"]}
    assert set(tables) == {"customers", "orders", "big_orders"}
    assert tables["big_orders"]["type"] == "view"

    customers = {c["name"]: c for c in tables["customers"]["columns"]}
    orders = {c["name"]: c for c in tables["orders"]["columns"]}
    assert customers["id"]["is_pk"] and customers["id"]["semantic_type"] == "id"
    assert customers["joined"]["semantic_type"] == "date"
    assert customers["active"]["semantic_type"] == "boolean"
    # Skaner: 2 ta noyob shahar -> kategoriya
    assert customers["city"]["semantic_type"] == "category"
    assert customers["city"]["stats"]["distinct_count"] == 2
    assert orders["customer_id"]["fk_column_id"] == customers["id"]["id"]
    assert orders["amount"]["semantic_type"] == "number"
    assert orders["amount"]["stats"]["min"] == 50 and orders["amount"]["stats"]["max"] == 250
    assert orders["ordered_at"]["semantic_type"] == "datetime"
    assert orders["payload"]["semantic_type"] == "other"

    values = client.get(f"{API}/columns/{customers['city']['id']}/values", headers=auth_header(admin_token)).json()
    assert values["values"] == ["Samarqand", "Toshkent"]

    preview = client.get(f"{API}/tables/{tables['orders']['id']}/preview", headers=auth_header(admin_token)).json()
    assert len(preview["rows"]) == 5
    assert preview["rows"][0][2] == 50
    assert [c["name"] for c in preview["columns"]] == ["id", "customer_id", "amount", "ordered_at", "payload"]

    assert db.scalar(select(AuditLog).where(AuditLog.action == "datasource.created")) is not None


def test_connection_failure_is_explained(client: TestClient, admin_token: str, source_db: Path) -> None:
    resp = client.post(
        f"{API}/data-sources", json={**SOURCE_BODY, "host": "unreachable"}, headers=auth_header(admin_token)
    )
    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "CONNECTION_FAILED"
    assert "reason" in error["details"]

    resp = client.post(f"{API}/data-sources/test", json=SOURCE_BODY, headers=auth_header(admin_token))
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_duplicate_name_conflict(client: TestClient, admin_token: str, source_db: Path) -> None:
    create_source(client, admin_token)
    resp = client.post(
        f"{API}/data-sources", json={**SOURCE_BODY, "name": "savdo BAZASI"}, headers=auth_header(admin_token)
    )
    assert resp.status_code == 409


def test_resync_marks_dropped_tables_inactive(client: TestClient, admin_token: str, source_db: Path) -> None:
    ds = create_source(client, admin_token)
    engine = create_engine(f"sqlite:///{source_db}")
    with engine.begin() as conn:
        conn.execute(text("DROP VIEW big_orders"))
        conn.execute(text("ALTER TABLE customers DROP COLUMN city"))
    engine.dispose()

    resp = client.post(f"{API}/data-sources/{ds['id']}/sync", headers=auth_header(admin_token))
    assert resp.status_code == 202
    job = client.get(f"{API}/jobs/{resp.json()['job_id']}", headers=auth_header(admin_token)).json()
    assert job["status"] == "success", job

    tree = client.get(f"{API}/data-sources/{ds['id']}/schema", headers=auth_header(admin_token)).json()
    tables = {t["name"]: t for s in tree["schemas"] for t in s["tables"]}
    assert set(tables) == {"customers", "orders"}
    assert "city" not in {c["name"] for c in tables["customers"]["columns"]}


def test_update_keeps_password_and_resyncs(client: TestClient, admin_token: str, source_db: Path, db: Session) -> None:
    ds = create_source(client, admin_token)
    resp = client.patch(
        f"{API}/data-sources/{ds['id']}",
        json={"name": "Yangi nom", "options": {"timeout_seconds": 30}},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Yangi nom"
    assert body["options"]["timeout_seconds"] == 30
    assert body["sync_job_id"] is not None
    stored = db.get(DataSource, uuid.UUID(ds["id"]))
    assert stored is not None and stored.secret_encrypted
    assert json.loads(decrypt(stored.secret_encrypted))["password"] == "secret-pass"

    log = db.scalar(select(AuditLog).where(AuditLog.action == "datasource.updated"))
    assert log is not None and "secret-pass" not in json.dumps(log.details)


def test_analyst_needs_permission(client: TestClient, admin_token: str, source_db: Path) -> None:
    ds = create_source(client, admin_token)
    analyst = create_user(client, admin_token, "analyst@smaug.uz", "analyst")
    token = login(client, "analyst@smaug.uz", "user-password-123")

    assert client.get(f"{API}/data-sources", headers=auth_header(token)).json() == []
    assert client.get(f"{API}/data-sources/{ds['id']}/schema", headers=auth_header(token)).status_code == 403
    assert client.post(f"{API}/data-sources", json=SOURCE_BODY, headers=auth_header(token)).status_code == 403

    group = client.post(f"{API}/groups", json={"name": "Tahlilchilar"}, headers=auth_header(admin_token)).json()
    client.post(
        f"{API}/groups/{group['id']}/members", json={"user_id": analyst["id"]}, headers=auth_header(admin_token)
    )
    resp = client.put(
        f"{API}/data-sources/{ds['id']}/permissions",
        json={"permissions": [{"group_id": group["id"], "level": "query_builder"}]},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 200
    assert resp.json() == [{"group_id": group["id"], "group_name": "Tahlilchilar", "level": "query_builder"}]

    listed = client.get(f"{API}/data-sources", headers=auth_header(token)).json()
    assert [(d["id"], d["access_level"]) for d in listed] == [(ds["id"], "query_builder")]
    assert client.get(f"{API}/data-sources/{ds['id']}/schema", headers=auth_header(token)).status_code == 200
    # Admin vazifasini boshqa foydalanuvchi ko'rmaydi
    assert client.get(f"{API}/jobs/{ds['sync_job_id']}", headers=auth_header(token)).status_code == 404


def test_viewer_has_no_direct_access(client: TestClient, admin_token: str, source_db: Path) -> None:
    ds = create_source(client, admin_token)
    create_user(client, admin_token, "viewer@smaug.uz", "viewer")
    token = login(client, "viewer@smaug.uz", "user-password-123")
    assert client.get(f"{API}/data-sources", headers=auth_header(token)).status_code == 403
    tree = client.get(f"{API}/data-sources/{ds['id']}/schema", headers=auth_header(admin_token)).json()
    city = next(
        c
        for s in tree["schemas"]
        for t in s["tables"]
        if t["name"] == "customers"
        for c in t["columns"]
        if c["name"] == "city"
    )
    # Ustun qiymatlari ham manba ma'lumoti: ruxsatsiz berilmaydi
    assert client.get(f"{API}/columns/{city['id']}/values", headers=auth_header(token)).status_code == 403


def test_delete_source(client: TestClient, admin_token: str, source_db: Path) -> None:
    ds = create_source(client, admin_token)
    assert client.delete(f"{API}/data-sources/{ds['id']}", headers=auth_header(admin_token)).status_code == 204
    assert client.get(f"{API}/data-sources/{ds['id']}", headers=auth_header(admin_token)).status_code == 404


# ---------------------------------------------------------------- Drayverlar (ulanishsiz)


def test_build_url_per_engine() -> None:
    base = {"host": "h", "port": None, "database": "d", "username": "u", "password": "p"}
    pg_url, pg_args = drivers.build_url(
        drivers.ConnParams(engine=SourceEngine.POSTGRES, options={"ssl_mode": "require"}, **base)
    )
    assert pg_url.drivername == "postgresql+psycopg" and pg_url.port == 5432
    assert pg_args["sslmode"] == "require"
    assert "default_transaction_read_only=on" in pg_args["options"]

    my_url, my_args = drivers.build_url(drivers.ConnParams(engine=SourceEngine.MYSQL, **base))
    assert my_url.drivername == "mysql+pymysql" and my_url.query["charset"] == "utf8mb4"
    assert "READ ONLY" in my_args["init_command"]

    ms_url, _ = drivers.build_url(
        drivers.ConnParams(engine=SourceEngine.MSSQL, options={"ssl_mode": "require"}, **base)
    )
    assert ms_url.query["driver"] == drivers.MSSQL_DRIVER
    assert ms_url.query["TrustServerCertificate"] == "yes"


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ('FATAL: password authentication failed for user "x"', "auth_failed"),
        ("(1045, \"Access denied for user 'x'@'y'\")", "auth_failed"),
        ('could not translate host name "nohost" to address', "host_not_found"),
        ("connection refused", "port_closed"),
        ('database "nope" does not exist', "database_not_found"),
        ("Login timeout expired", "timeout"),
        ("server does not support SSL, but SSL was required", "ssl_error"),
    ],
)
def test_classify_error(message: str, reason: str) -> None:
    assert drivers.classify_error(Exception(message)).reason == reason


def test_readonly_sql() -> None:
    assert "GRANT SELECT ON ALL TABLES" in drivers.readonly_sql(SourceEngine.POSTGRES, "sales")
    assert "GRANT SELECT, SHOW VIEW ON `sales`.*" in drivers.readonly_sql(SourceEngine.MYSQL, "sales")
    assert "db_datareader" in drivers.readonly_sql(SourceEngine.MSSQL, "sales")


def test_scheduler_queues_due_jobs_once(client: TestClient, admin_token: str, source_db: Path, db: Session) -> None:
    from datetime import timedelta

    from app.db.base import utcnow
    from app.jobs.models import Job, JobType
    from app.jobs.scheduler import tick

    ds = create_source(client, admin_token)
    assert tick() == 0  # hozirgina sinxronlandi va skanerlandi

    stored = db.get(DataSource, uuid.UUID(ds["id"]))
    assert stored is not None
    stored.last_synced_at = utcnow() - timedelta(hours=2)
    stored.last_scanned_at = utcnow() - timedelta(days=2)
    old = utcnow() - timedelta(days=3)
    for job in db.scalars(select(Job).where(Job.target_id == stored.id)):
        job.created_at = old
    db.commit()

    assert tick() == 2
    jobs = db.scalars(select(Job).where(Job.target_id == stored.id, Job.created_at > old)).all()
    assert sorted(j.type for j in jobs) == [JobType.SCAN, JobType.SYNC]
    # Xuddi shu daqiqada qayta tekshiruv yangi vazifa qo'ymaydi
    assert tick() == 0
