"""/query va /questions: SQLite fayl tashqi baza o'rnida, fayllar manbasi esa haqiqiy DuckDB."""

import threading
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.collections.models import Collection, CollectionLevel, CollectionPermission
from app.query import executor
from app.query.models import ExecutionStatus, QueryExecution, QueryMode
from app.query.store import MemoryStore, store
from app.users.models import User
from tests.conftest import API, auth_header, create_user, login
from tests.test_datasources import create_source, source_db  # noqa: F401 - fixture
from tests.test_files import run_import, upload

ENDLESS = "WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM r) SELECT count(*) FROM r"


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    assert isinstance(store, MemoryStore)
    store.clear()


class Env:
    def __init__(self, client: TestClient, token: str, ds: dict[str, Any]) -> None:
        self.client = client
        self.token = token
        self.ds = ds
        tree = self.get(f"/data-sources/{ds['id']}/schema").json()
        self.tables = {t["name"]: t for s in tree["schemas"] for t in s["tables"]}

    def get(self, path: str, token: str | None = None) -> Any:
        return self.client.get(f"{API}{path}", headers=auth_header(token or self.token))

    def post(self, path: str, body: dict[str, Any] | None = None, token: str | None = None) -> Any:
        return self.client.post(f"{API}{path}", json=body or {}, headers=auth_header(token or self.token))

    def sql(self, sql: str, token: str | None = None, **extra: Any) -> Any:
        return self.post("/query/run", {"data_source_id": self.ds["id"], "mode": "sql", "sql": sql, **extra}, token)

    def spec(self, table: str, **spec: Any) -> dict[str, Any]:
        return {"source": {"table_id": self.tables[table]["id"]}, **spec}

    def builder(self, spec: dict[str, Any], token: str | None = None) -> Any:
        body = {"data_source_id": self.ds["id"], "mode": "builder", "query_spec": spec}
        return self.post("/query/run", body, token)


@pytest.fixture()
def env(client: TestClient, admin_token: str, source_db: Path) -> Env:  # noqa: F811
    return Env(client, admin_token, create_source(client, admin_token))


def analyst(env: Env, level: str | None, email: str = "analyst@smaug.uz") -> tuple[str, dict[str, Any]]:
    """Analyst yaratadi; level berilsa, guruh orqali manbaga ruxsat beradi."""
    user = create_user(env.client, env.token, email, "analyst")
    group = env.post("/groups", {"name": f"g-{email}"}).json()
    env.post(f"/groups/{group['id']}/members", {"user_id": user["id"]})
    if level:
        resp = env.client.put(
            f"{API}/data-sources/{env.ds['id']}/permissions",
            json={"permissions": [{"group_id": group["id"], "level": level}]},
            headers=auth_header(env.token),
        )
        assert resp.status_code == 200, resp.text
    return login(env.client, email, "user-password-123"), group


# ---------------------------------------------------------------- SQL muharriri


def test_run_sql_history_and_log(env: Env, db: Session) -> None:
    resp = env.sql("SELECT city, count(*) AS total FROM customers GROUP BY city ORDER BY city")
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["columns"] == [{"name": "city", "type": "string"}, {"name": "total", "type": "number"}]
    assert result["rows"] == [["Samarqand", 2], ["Toshkent", 3]]
    assert result["row_count"] == 2 and result["truncated"] is False and result["cached"] is False
    assert result["suggested_viz"] == "bar"
    assert result["sql"].endswith("LIMIT 10001")

    history = env.get("/query/history").json()
    assert [(h["id"], h["status"], h["row_count"]) for h in history] == [(result["execution_id"], "success", 2)]
    record = db.get(QueryExecution, uuid.UUID(result["execution_id"]))
    assert record is not None and len(record.sql_hash) == 64


@pytest.mark.parametrize("sql", ["DELETE FROM customers", "DROP TABLE customers", "SELECT 1; DROP TABLE x"])
def test_write_statements_are_rejected(env: Env, sql: str) -> None:
    resp = env.sql(sql)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "QUERY_NOT_ALLOWED"


def test_percent_and_colon_in_sql(env: Env) -> None:
    resp = env.sql("SELECT name, '10:30 100%' AS note FROM customers WHERE name LIKE '%1'")
    assert resp.json()["rows"] == [["Mijoz 1", "10:30 100%"]]


def test_row_limit_truncates(env: Env) -> None:
    env.client.patch(
        f"{API}/data-sources/{env.ds['id']}", json={"options": {"max_rows": 3}}, headers=auth_header(env.token)
    )
    for sql in ("SELECT id FROM customers", "SELECT id FROM customers LIMIT 100"):
        result = env.sql(sql).json()
        assert result["row_count"] == 3 and result["truncated"] is True
    exact = env.sql("SELECT id FROM customers LIMIT 3").json()
    assert exact["row_count"] == 3 and exact["truncated"] is False


def test_cache(env: Env) -> None:
    sql = "SELECT count(*) FROM customers"
    assert env.sql(sql).json()["cached"] is False
    second = env.sql(sql).json()
    assert second["cached"] is True and second["rows"] == [[5]] and second["suggested_viz"] == "kpi"
    assert env.sql(sql, use_cache=False).json()["cached"] is False


def test_failed_query_is_reported_and_logged(env: Env) -> None:
    resp = env.sql("SELECT missing_column FROM customers")
    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "QUERY_FAILED" and "missing_column" in error["details"]["detail"]
    assert env.get("/query/history").json()[0]["status"] == "failed"


def test_timeout(env: Env) -> None:
    env.client.patch(
        f"{API}/data-sources/{env.ds['id']}", json={"options": {"timeout_seconds": 1}}, headers=auth_header(env.token)
    )
    started = time.monotonic()
    resp = env.sql(ENDLESS)
    assert resp.json()["error"]["code"] == "QUERY_TIMEOUT", resp.text
    assert time.monotonic() - started < 10
    assert env.get("/query/history").json()[0]["status"] == "timeout"


def test_cancel_running_query(env: Env) -> None:
    execution_id = uuid.uuid4()
    threading.Timer(0.5, executor.request_cancel, [execution_id]).start()
    resp = env.sql(ENDLESS, execution_id=str(execution_id))
    assert resp.json()["error"]["details"]["reason"] == "cancelled", resp.text
    assert env.get("/query/history").json()[0]["status"] == "cancelled"
    # Bir xil execution_id qayta ishlatilmaydi
    assert env.sql("SELECT 1", execution_id=str(execution_id)).status_code == 409


def test_cancel_endpoint_permissions(env: Env, db: Session) -> None:
    owner, _ = analyst(env, "sql")
    other, _ = analyst(env, None, "other@smaug.uz")
    user_id = uuid.UUID(env.get("/me", owner).json()["id"])
    org_id = db.scalars(select(User.org_id)).first()
    record = QueryExecution(org_id=org_id, user_id=user_id, mode=QueryMode.SQL, sql_hash="x" * 64)
    db.add(record)
    db.commit()

    assert env.post(f"/query/{record.id}/cancel", token=other).status_code == 404
    assert env.post(f"/query/{record.id}/cancel", token=owner).status_code == 202
    record.status = ExecutionStatus.SUCCESS
    db.commit()
    assert env.post(f"/query/{record.id}/cancel").status_code == 409


def test_access_levels(env: Env) -> None:
    spec = env.spec("customers", aggregations=[{"func": "count"}])
    builder_only, _ = analyst(env, "query_builder")
    assert env.builder(spec, builder_only).status_code == 200
    assert env.sql("SELECT 1", builder_only).status_code == 403

    nobody, _ = analyst(env, None, "nobody@smaug.uz")
    assert env.builder(spec, nobody).status_code == 403
    assert env.sql("SELECT 1", nobody).status_code == 403

    create_user(env.client, env.token, "viewer@smaug.uz", "viewer")
    viewer = login(env.client, "viewer@smaug.uz", "user-password-123")
    assert env.sql("SELECT 1", viewer).status_code == 403
    assert env.builder(spec, viewer).status_code == 403
    assert env.get("/query/history", viewer).status_code == 403


# ---------------------------------------------------------------- Query builder


def test_builder_run_and_compile(env: Env) -> None:
    spec = env.spec(
        "orders",
        group_by=[{"column": "ordered_at", "step": "month"}],
        aggregations=[{"func": "sum", "column": "amount"}],
        filters=[{"column": "amount", "op": "gt", "value": 50}],
    )
    compiled = env.post("/query/compile", {"data_source_id": env.ds["id"], "query_spec": spec})
    assert compiled.status_code == 200, compiled.text
    assert "sum" in compiled.json()["sql"] and "> 50" in compiled.json()["sql"]

    result = env.builder(spec).json()
    assert result["columns"] == [{"name": "ordered_at", "type": "date"}, {"name": "sum_amount", "type": "number"}]
    assert result["rows"] == [["2024-02-01", 700]]
    assert result["suggested_viz"] == "line"


def test_builder_unknown_table_and_column(env: Env) -> None:
    missing = {"source": {"table_id": str(uuid.uuid4())}}
    assert env.builder(missing).status_code == 404
    bad = env.builder(env.spec("customers", columns=["password"]))
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------- Fayllar


def files_env(client: TestClient, token: str) -> Env:
    for name, content in (
        ("savdo.csv", b"hudud,summa,sana\nToshkent,100,2024-01-05\nSamarqand,50,2024-02-10\nToshkent,300,2024-02-11\n"),
        ("hudud.csv", b"hudud,viloyat\nToshkent,poytaxt\nSamarqand,markaz\n"),
    ):
        uploaded = upload(client, token, name, content).json()
        run_import(client, token, uploaded["id"], {"sheets": [{}]})
    sources = client.get(f"{API}/data-sources", headers=auth_header(token)).json()
    return Env(client, token, next(s for s in sources if s["engine"] == "files"))


def test_sql_over_files(client: TestClient, admin_token: str) -> None:
    env = files_env(client, admin_token)
    resp = env.sql(
        "SELECT h.viloyat, sum(s.summa) AS jami FROM savdo s JOIN files.hudud h USING (hudud) GROUP BY 1 ORDER BY 2"
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["rows"] == [["markaz", 50], ["poytaxt", 400]]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM '/etc/passwd'",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM f0.data",
        "SELECT * FROM mavjud_emas",
    ],
)
def test_files_sql_cannot_escape(client: TestClient, admin_token: str, sql: str) -> None:
    resp = files_env(client, admin_token).sql(sql)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "QUERY_NOT_ALLOWED"


def test_duckdb_sandbox_without_validator(client: TestClient, admin_token: str, tmp_path: Path) -> None:
    """Tekshiruvchi aylanib o'tilsa ham DuckDB fayl tizimiga kira olmaydi."""
    secret = tmp_path / "secret.txt"
    secret.write_text("sir")
    for sql in (f"SELECT * FROM read_text('{secret}')", f"COPY (SELECT 1) TO '{tmp_path / 'out.csv'}'"):
        with pytest.raises(executor.QueryExecutionError):
            executor.run_on_files(sql, [], {}, execution_id=uuid.uuid4(), timeout=5, max_rows=10)
    assert not (tmp_path / "out.csv").exists()
    with pytest.raises(executor.QueryExecutionError):
        executor.run_on_files(
            "SET enable_external_access = true", [], {}, execution_id=uuid.uuid4(), timeout=5, max_rows=10
        )


def test_duckdb_timeout(client: TestClient) -> None:
    sql = "SELECT sum(hash(a.i * b.i)) FROM range(1000000) a(i), range(1000000) b(i)"
    with pytest.raises(executor.QueryExecutionError) as info:
        executor.run_on_files(sql, [], {}, execution_id=uuid.uuid4(), timeout=1, max_rows=10)
    assert info.value.reason == "timeout"


def test_builder_over_files(client: TestClient, admin_token: str) -> None:
    env = files_env(client, admin_token)
    token, _ = analyst_without_grant(env)
    spec = env.spec(
        "savdo",
        group_by=[{"column": "sana", "step": "month"}],
        aggregations=[{"func": "median", "column": "summa"}],
        filters=[{"column": "hudud", "op": "contains", "value": "tosh"}],
        order_by=[{"by": "sana"}],
    )
    result = env.builder(spec, token)
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == [["2024-01-01", 100], ["2024-02-01", 300]]
    assert "median" in result.json()["sql"]


def test_sql_question_as_source_over_files(client: TestClient, admin_token: str) -> None:
    env = files_env(client, admin_token)
    sql = "SELECT hudud, summa, '10:30 100%' AS izoh FROM savdo WHERE hudud LIKE 'T%' ORDER BY summa"
    inner = create_question(env, mode="sql", sql=sql).json()
    env.post(f"/questions/{inner['id']}/results")
    result = env.builder(
        {
            "source": {"question_id": inner["id"]},
            "filters": [{"column": "izoh", "op": "contains", "value": "0%"}],
            "group_by": [{"column": "izoh"}],
            "aggregations": [{"func": "sum", "column": "summa"}],
        }
    )
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == [["10:30 100%", 400]]


def analyst_without_grant(env: Env) -> tuple[str, None]:
    """Fayllar manbasida Analyst'ga alohida ruxsat kerak emas."""
    create_user(env.client, env.token, "files@smaug.uz", "analyst")
    return login(env.client, "files@smaug.uz", "user-password-123"), None


def test_replaced_file_invalidates_cache(client: TestClient, admin_token: str) -> None:
    env = files_env(client, admin_token)
    sql = "SELECT sum(summa) FROM savdo"
    assert env.sql(sql).json()["rows"] == [[450]]
    file_id = next(f for f in env.get("/files").json() if f["table_name"] == "savdo")["id"]
    env.client.post(
        f"{API}/files/{file_id}/replace",
        files={"file": ("savdo.csv", b"hudud,summa,sana\nToshkent,7,2024-01-05\n")},
        headers=auth_header(env.token),
    )
    result = env.sql(sql).json()
    assert result["rows"] == [[7]] and result["cached"] is False


# ---------------------------------------------------------------- Saqlangan so'rovlar


def create_question(env: Env, token: str | None = None, **body: Any) -> Any:
    payload = {"name": "Savol", "data_source_id": env.ds["id"], **body}
    return env.post("/questions", payload, token)


def patch(env: Env, path: str, body: dict[str, Any], token: str | None = None) -> Any:
    return env.client.patch(f"{API}{path}", json=body, headers=auth_header(token or env.token))


def test_question_crud(env: Env, db: Session) -> None:
    resp = create_question(
        env,
        mode="builder",
        query_spec=env.spec("customers", group_by=[{"column": "city"}], aggregations=[{"func": "count"}]),
        viz_type="bar",
        viz_settings={"legend": False},
    )
    assert resp.status_code == 201, resp.text
    question = resp.json()
    assert question["result_columns"] == [{"name": "city", "type": "category"}, {"name": "count", "type": "number"}]
    assert question["can_edit"] is True

    qid = question["id"]
    results = env.post(f"/questions/{qid}/results").json()
    assert sorted(results["rows"]) == [["Samarqand", 2], ["Toshkent", 3]]

    updated = patch(env, f"/questions/{qid}", {"name": "Shaharlar", "mode": "sql", "sql": "SELECT 1 AS a"}).json()
    assert updated["name"] == "Shaharlar" and updated["mode"] == "sql" and updated["query_spec"] is None
    assert updated["viz_settings"] == {"legend": False}
    assert env.post(f"/questions/{qid}/results").json()["rows"] == [[1]]
    assert env.get(f"/questions/{qid}").json()["result_columns"] == [{"name": "a", "type": "number"}]
    assert [q["id"] for q in env.get("/questions?search=SHAHAR").json()] == [qid]
    assert env.get("/questions?search=yoq").json() == []

    assert env.client.delete(f"{API}/questions/{qid}", headers=auth_header(env.token)).status_code == 204
    assert env.get(f"/questions/{qid}").status_code == 404
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"question.created", "question.updated", "question.deleted"} <= actions


@pytest.mark.parametrize(
    "body",
    [
        {"mode": "sql", "sql": "DROP TABLE customers"},
        {"mode": "sql"},
        {"mode": "builder", "sql": "SELECT 1"},
        {"mode": "sql", "sql": "SELECT 1", "viz_type": "radar"},
        {"mode": "sql", "sql": "SELECT 1", "viz_settings": {"x": "a" * 30_000}},
        {"mode": "sql", "sql": "SELECT 1", "collection_id": str(uuid.uuid4())},
    ],
)
def test_question_is_validated_on_save(env: Env, body: dict[str, Any]) -> None:
    assert create_question(env, **body).status_code in (400, 404, 422)
    assert env.get("/questions").json() == []


def test_update_rejects_mismatched_query(env: Env) -> None:
    qid = create_question(env, mode="sql", sql="SELECT 1").json()["id"]
    assert patch(env, f"/questions/{qid}", {"mode": "builder"}).status_code == 422
    assert patch(env, f"/questions/{qid}", {"sql": "DELETE FROM customers"}).status_code == 400


def test_question_access_follows_collections(env: Env, db: Session) -> None:
    owner, _ = analyst(env, "sql")
    question = create_question(env, owner, mode="sql", sql="SELECT count(*) AS n FROM customers").json()
    qid = question["id"]

    viewer_user = create_user(env.client, env.token, "viewer@smaug.uz", "viewer")
    viewer = login(env.client, "viewer@smaug.uz", "user-password-123")
    stranger, _ = analyst(env, None, "stranger@smaug.uz")
    for token in (viewer, stranger):
        assert env.get(f"/questions/{qid}", token).status_code == 404
        assert env.post(f"/questions/{qid}/results", token=token).status_code == 404
        assert env.get("/questions", token).json() == []

    # Kolleksiya ruxsati (API 4-bosqichda, model tayyor)
    group = env.post("/groups", {"name": "Ko'ruvchilar"}).json()
    env.post(f"/groups/{group['id']}/members", {"user_id": viewer_user["id"]})
    org_id = db.scalars(select(User.org_id)).first()
    collection = Collection(org_id=org_id, name="Savdo")
    db.add(collection)
    db.flush()
    db.add(
        CollectionPermission(collection_id=collection.id, group_id=uuid.UUID(group["id"]), level=CollectionLevel.VIEW)
    )
    db.commit()
    assert patch(env, f"/questions/{qid}", {"collection_id": str(collection.id)}).status_code == 200

    seen = env.get(f"/questions/{qid}", viewer).json()
    assert seen["sql"] is None and seen["query_spec"] is None and seen["can_edit"] is False
    result = env.post(f"/questions/{qid}/results", token=viewer)
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == [[5]] and result.json()["sql"] is None
    record = db.get(QueryExecution, uuid.UUID(result.json()["execution_id"]))
    assert record is not None and record.sql_text is None
    assert patch(env, f"/questions/{qid}", {"name": "x"}, viewer).status_code == 403


def test_owner_loses_question_with_source_access(env: Env) -> None:
    owner, _ = analyst(env, "sql")
    qid = create_question(env, owner, mode="sql", sql="SELECT 1").json()["id"]
    assert env.post(f"/questions/{qid}/results", token=owner).status_code == 200
    env.client.put(
        f"{API}/data-sources/{env.ds['id']}/permissions", json={"permissions": []}, headers=auth_header(env.token)
    )
    assert env.get(f"/questions/{qid}", owner).status_code == 404
    assert env.post(f"/questions/{qid}/results", token=owner).status_code == 404


def test_question_as_builder_source(env: Env) -> None:
    inner = create_question(env, mode="sql", sql="SELECT city, id FROM customers WHERE name LIKE 'Mijoz%'").json()
    outer_spec = {
        "source": {"question_id": inner["id"]},
        "group_by": [{"column": "city"}],
        "aggregations": [{"func": "count"}],
        "order_by": [{"by": "city"}],
    }
    # SQL savolning ustunlari birinchi bajarilganda ma'lum bo'ladi
    assert env.builder(outer_spec).status_code == 422
    env.post(f"/questions/{inner['id']}/results")
    result = env.builder(outer_spec)
    assert result.status_code == 200, result.text
    assert result.json()["rows"] == [["Samarqand", 2], ["Toshkent", 3]]

    built = create_question(
        env, mode="builder", query_spec=env.spec("orders", filters=[{"column": "amount", "op": "gt", "value": 100}])
    ).json()
    chained = env.builder({"source": {"question_id": built["id"]}, "aggregations": [{"func": "count"}]})
    assert chained.json()["rows"] == [[3]], chained.text

    loop = patch(env, f"/questions/{built['id']}", {"query_spec": {"source": {"question_id": built["id"]}}})
    assert loop.status_code == 422

    # Ko'ra olmaydigan savolni manba qilib bo'lmaydi
    other, _ = analyst(env, "sql")
    assert env.builder({"source": {"question_id": built["id"]}}, other).status_code == 404


def test_question_survives_deleted_source(env: Env) -> None:
    qid = create_question(env, mode="sql", sql="SELECT 1").json()["id"]
    env.client.delete(f"{API}/data-sources/{env.ds['id']}", headers=auth_header(env.token))
    assert env.get(f"/questions/{qid}").status_code == 200
    assert env.post(f"/questions/{qid}/results").status_code == 404
