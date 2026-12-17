"""TZ v2, 1-bosqich: maydonlar katalogi, maydon orqali filtr ulanishi, bog'liq filtrlar va SQL teglari."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.core.errors import AppError
from app.datasources.models import SourceEngine
from app.query import template
from tests.conftest import API, auth_header
from tests.test_dashboards import CITY_FILTER, city_question, dashboard, layout, rows
from tests.test_datasources import create_source, source_db  # noqa: F401 - fixture
from tests.test_query_api import (
    Env,
    _clear_cache,  # noqa: F401 - autouse fixture
    analyst,
    create_question,
    patch,
)


@pytest.fixture()
def env(client: TestClient, admin_token: str, source_db: Path) -> Env:  # noqa: F811
    return Env(client, admin_token, create_source(client, admin_token))


def column_id(env: Env, table: str, column: str) -> str:
    tree = env.get(f"/data-sources/{env.ds['id']}/schema").json()
    for schema in tree["schemas"]:
        for item in schema["tables"]:
            if item["name"] == table:
                return next(c["id"] for c in item["columns"] if c["name"] == column)
    raise AssertionError(table)


def city_field(env: Env, token: str | None = None) -> Any:
    return env.post(
        "/semantic-fields",
        {"name": "Shahar", "type": "category", "column_ids": [column_id(env, "customers", "city")]},
        token,
    )


# ---------------------------------------------------------------- Katalog


def test_field_crud(env: Env, db: Session) -> None:
    created = city_field(env)
    assert created.status_code == 201, created.text
    field = created.json()
    assert [(c["table"], c["column"], c["is_active"]) for c in field["columns"]] == [("customers", "city", True)]
    assert city_field(env).status_code == 409

    # Tur mos emas: sana maydoniga matn ustuni ulanmaydi
    wrong = env.post(
        "/semantic-fields", {"name": "Sana", "type": "date", "column_ids": [column_id(env, "customers", "city")]}
    )
    assert wrong.status_code == 422
    date_field = env.post(
        "/semantic-fields",
        {
            "name": "Sana",
            "type": "date",
            "column_ids": [column_id(env, "customers", "joined"), column_id(env, "orders", "ordered_at")],
        },
    )
    assert date_field.status_code == 201, date_field.text
    assert len(date_field.json()["columns"]) == 2

    updated = patch(
        env, f"/semantic-fields/{date_field.json()['id']}", {"column_ids": [column_id(env, "orders", "ordered_at")]}
    )
    assert updated.status_code == 200, updated.text
    assert [c["table"] for c in updated.json()["columns"]] == ["orders"]
    assert patch(env, f"/semantic-fields/{field['id']}", {"type": "number"}).status_code == 422

    assert [f["name"] for f in env.get("/semantic-fields").json()] == ["Sana", "Shahar"]
    deleted = env.client.delete(f"{API}/semantic-fields/{date_field.json()['id']}", headers=auth_header(env.token))
    assert deleted.status_code == 204
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"semantic_field.created", "semantic_field.updated", "semantic_field.deleted"} <= actions


def test_field_permissions(env: Env) -> None:
    analyst_token, _ = analyst(env, "sql")
    assert city_field(env, analyst_token).status_code == 403
    field = city_field(env).json()
    assert env.get("/semantic-fields", analyst_token).status_code == 200
    assert patch(env, f"/semantic-fields/{field['id']}", {"name": "x"}, analyst_token).status_code == 403


# ---------------------------------------------------------------- Filtrlar


def test_filter_bound_to_field_maps_cards_automatically(env: Env) -> None:
    field = city_field(env).json()
    question = city_question(env)
    board = dashboard(
        env,
        filters=[{**CITY_FILTER, "field_id": field["id"]}],
        cards=[{"card_type": "viz", "question_id": question["id"], "layout": layout()}],
    )
    assert board.status_code == 201, board.text
    card = board.json()["cards"][0]
    assert card["filter_mappings"] == {} and card["effective_mappings"] == {"shahar": "city"}

    url = f"/dashboards/{board.json()['id']}/cards/{card['id']}/results"
    assert rows(env.post(url, {"filters": {"shahar": {"op": "in", "value": ["Samarqand"]}}})) == [["Samarqand", 2]]

    # Ishlatilayotgan maydon o'chirilmaydi
    in_use = env.client.delete(f"{API}/semantic-fields/{field['id']}", headers=auth_header(env.token))
    assert in_use.status_code == 422


def test_filter_field_type_must_match(env: Env) -> None:
    field = city_field(env).json()
    resp = dashboard(env, filters=[{"id": "sana", "name": "Sana", "type": "date", "field_id": field["id"]}])
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "filters",
    [
        [{**CITY_FILTER, "depends_on": ["shahar"]}],
        [{**CITY_FILTER, "depends_on": ["yoq"]}],
        [
            {**CITY_FILTER, "depends_on": ["mijoz"]},
            {"id": "mijoz", "name": "Mijoz", "type": "category", "depends_on": ["shahar"]},
        ],
        [CITY_FILTER, {"id": "sana", "name": "Sana", "type": "date", "depends_on": ["shahar"]}],
    ],
)
def test_invalid_filter_dependencies(env: Env, filters: list[dict[str, Any]]) -> None:
    assert dashboard(env, filters=filters).status_code == 422


def test_cascade_filter_values(env: Env) -> None:
    spec = env.spec("customers", aggregations=[{"func": "count"}], group_by=[{"column": "name"}])
    question = create_question(env, name="Mijozlar", mode="builder", query_spec=spec).json()
    board = dashboard(
        env,
        filters=[CITY_FILTER, {"id": "mijoz", "name": "Mijoz", "type": "category", "depends_on": ["shahar"]}],
        cards=[
            {
                "card_type": "viz",
                "question_id": question["id"],
                "layout": layout(),
                "filter_mappings": {"shahar": "city", "mijoz": "name"},
            }
        ],
    ).json()
    url = f"/dashboards/{board['id']}/filters/mijoz/values"

    everyone = env.post(url, {})
    assert everyone.status_code == 200, everyone.text
    assert everyone.json()["values"] == [f"Mijoz {i}" for i in range(1, 6)]
    toshkent = env.post(url, {"filters": {"shahar": {"op": "in", "value": ["Toshkent"]}}}).json()
    assert toshkent["values"] == ["Mijoz 1", "Mijoz 3", "Mijoz 5"]
    searched = env.post(url, {"filters": {"shahar": {"op": "in", "value": ["Toshkent"]}}, "q": "3"}).json()
    assert searched["values"] == ["Mijoz 3"]

    assert env.post(f"/dashboards/{board['id']}/filters/yoq/values", {}).status_code == 404


def test_required_filter(env: Env) -> None:
    question = city_question(env)
    board = dashboard(
        env,
        filters=[{**CITY_FILTER, "required": True}],
        cards=[
            {
                "card_type": "viz",
                "question_id": question["id"],
                "layout": layout(),
                "filter_mappings": {"shahar": "city"},
            }
        ],
    ).json()
    url = f"/dashboards/{board['id']}/cards/{board['cards'][0]['id']}/results"
    missing = env.post(url)
    assert missing.status_code == 422 and missing.json()["error"]["code"] == "FILTER_REQUIRED"
    assert rows(env.post(url, {"filters": {"shahar": {"op": "eq", "value": "Toshkent"}}})) == [["Toshkent", 3]]


def test_text_and_boolean_filters(env: Env) -> None:
    spec = env.spec("customers", columns=["name"], order_by=[{"by": "name"}])
    question = create_question(env, name="Ro'yxat", mode="builder", query_spec=spec).json()
    board = dashboard(
        env,
        filters=[
            {"id": "qidiruv", "name": "Qidiruv", "type": "text"},
            {"id": "faol", "name": "Faol", "type": "boolean"},
        ],
        cards=[
            {
                "card_type": "viz",
                "question_id": question["id"],
                "layout": layout(),
                "filter_mappings": {"qidiruv": "name", "faol": "active"},
            }
        ],
    )
    assert board.status_code == 201, board.text
    url = f"/dashboards/{board.json()['id']}/cards/{board.json()['cards'][0]['id']}/results"
    both = {"filters": {"qidiruv": {"op": "contains", "value": "mijoz"}, "faol": {"op": "eq", "value": True}}}
    assert rows(env.post(url, both)) == [["Mijoz 1"], ["Mijoz 3"], ["Mijoz 5"]]
    bad = env.post(url, {"filters": {"faol": {"op": "in", "value": [True]}}})
    assert bad.status_code == 422


# ---------------------------------------------------------------- SQL teglari


OPTIONAL_CITY = "SELECT name FROM customers WHERE 1=1 [[AND city IN ({{shahar}})]] ORDER BY name"


def test_render_template() -> None:
    plain = template.render(OPTIONAL_CITY, SourceEngine.POSTGRES)
    assert "city" not in plain.display() and plain.params == {}

    tagged = template.render(OPTIONAL_CITY, SourceEngine.POSTGRES, {"shahar": ["A", "B'"]})
    assert tagged.params == {"__t_shahar_0": "A", "__t_shahar_1": "B'"}
    assert "IN ('A', 'B''')" in tagged.display()
    bound = str(tagged.text())
    assert ":__t_shahar_0" in bound and "'A'" not in bound

    assert template.tags_of("{{a}} {{ b }} {{a}}") == ["a", "b"]
    for sql, values in [
        ("SELECT 1 WHERE id = {{id}}", {}),
        ("SELECT 1 WHERE id = :id", {}),
        ("SELECT 1 [[ WHERE 1=1", {}),
        ("SELECT 1 [[ [[x]] ]]", {}),
        ("SELECT 1 WHERE id = {{id}}", {"id": {"a": 1}}),
    ]:
        with pytest.raises(AppError):
            template.render(sql, SourceEngine.POSTGRES, values)


def test_sql_tags_in_editor(env: Env) -> None:
    assert [r[0] for r in rows(env.sql(OPTIONAL_CITY))] == [f"Mijoz {i}" for i in range(1, 6)]
    picked = env.sql(OPTIONAL_CITY, parameters={"shahar": ["Samarqand"]})
    assert rows(picked) == [["Mijoz 2"], ["Mijoz 4"]]
    # Qiymat matnga qo'shilmaydi: injection oddiy satr bo'lib qoladi
    assert rows(env.sql(OPTIONAL_CITY, parameters={"shahar": ["x') OR ('1'='1"]})) == []

    required = "SELECT name FROM customers WHERE id = {{id}}"
    missing = env.sql(required)
    assert missing.status_code == 400 and "id" in missing.json()["error"]["message"]
    assert rows(env.sql(required, parameters={"id": 2})) == [["Mijoz 2"]]


def test_sql_tags_on_dashboard(env: Env) -> None:
    sql = "SELECT name, city FROM customers WHERE id <= {{chegara}} [[AND city IN ({{shahar}})]]"
    question = create_question(env, name="Teglar", mode="sql", sql=sql)
    assert question.status_code == 201, question.text  # majburiy teg saqlashga to'sqinlik qilmaydi
    qid = question.json()["id"]
    card = {
        "card_type": "viz",
        "question_id": qid,
        "layout": layout(),
        "filter_mappings": {"shahar": "{{shahar}}", "chegara": "{{chegara}}"},
    }
    limit_filter = {"id": "chegara", "name": "Chegara", "type": "number", "default": {"op": "lte", "value": 4}}
    board = dashboard(env, filters=[CITY_FILTER, limit_filter], cards=[card])
    assert board.status_code == 201, board.text
    url = f"/dashboards/{board.json()['id']}/cards/{board.json()['cards'][0]['id']}/results"

    assert sorted(r[0] for r in rows(env.post(url))) == ["Mijoz 1", "Mijoz 2", "Mijoz 3", "Mijoz 4"]
    toshkent = {"filters": {"shahar": {"op": "in", "value": ["Toshkent"]}}}
    assert sorted(r[0] for r in rows(env.post(url, toshkent))) == ["Mijoz 1", "Mijoz 3"]
    # Majburiy teg filtri o'chirilsa so'rov bajarilmaydi
    assert env.post(url, {"filters": {"chegara": None}}).status_code == 400
    # Oraliq amali tegga qo'llanmaydi
    between = {"filters": {"chegara": {"op": "between", "value": [1, 2]}}}
    assert env.post(url, between).status_code == 422

    wrong = dashboard(env, filters=[CITY_FILTER], cards=[{**card, "filter_mappings": {"shahar": "{{yoq}}"}}])
    assert wrong.status_code == 422


def test_sql_tags_with_column_filter(env: Env) -> None:
    """Teg va natija ustuni filtri birga: SQL savol ichki so'rov bo'ladi, teg qiymati ichida qoladi."""
    sql = "SELECT name, city FROM customers WHERE 1=1 [[AND id <= {{chegara}}]]"
    qid = create_question(env, name="Aralash", mode="sql", sql=sql).json()["id"]
    assert env.post(f"/questions/{qid}/results").status_code == 200
    board = dashboard(
        env,
        filters=[CITY_FILTER, {"id": "chegara", "name": "Chegara", "type": "number"}],
        cards=[
            {
                "card_type": "viz",
                "question_id": qid,
                "layout": layout(),
                "filter_mappings": {"shahar": "city", "chegara": "{{chegara}}"},
            }
        ],
    ).json()
    url = f"/dashboards/{board['id']}/cards/{board['cards'][0]['id']}/results"
    body = {"filters": {"shahar": {"op": "in", "value": ["Toshkent"]}, "chegara": {"op": "lte", "value": 3}}}
    assert sorted(r[0] for r in rows(env.post(url, body))) == ["Mijoz 1", "Mijoz 3"]
