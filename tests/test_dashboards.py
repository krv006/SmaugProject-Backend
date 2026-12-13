"""4-bosqich: kolleksiyalar, dashboardlar, global filtrlar, eksport va qidiruv."""

import csv
import io
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.collections.models import Collection
from app.query.schemas import ResultColumn, RunOut
from app.questions.export import content_disposition, to_csv
from tests.conftest import API, auth_header, create_user, login
from tests.test_datasources import create_source, source_db  # noqa: F401 - fixture
from tests.test_query_api import (
    Env,
    _clear_cache,  # noqa: F401 - autouse fixture
    analyst,
    create_question,
    patch,
)

COUNT_BY_CITY = {
    "aggregations": [{"func": "count"}],
    "group_by": [{"column": "city"}],
    "order_by": [{"by": "city"}],
}
DATE_FILTER = {"id": "sana", "name": "Sana", "type": "date"}
CITY_FILTER = {"id": "shahar", "name": "Shahar", "type": "category"}


@pytest.fixture()
def env(client: TestClient, admin_token: str, source_db: Path) -> Env:  # noqa: F811
    return Env(client, admin_token, create_source(client, admin_token))


def put(env: Env, path: str, body: dict[str, Any], token: str | None = None) -> Any:
    return env.client.put(f"{API}{path}", json=body, headers=auth_header(token or env.token))


def delete(env: Env, path: str, token: str | None = None) -> Any:
    return env.client.delete(f"{API}{path}", headers=auth_header(token or env.token))


def layout(x: int = 0, y: int = 0, w: int = 6, h: int = 4) -> dict[str, int]:
    return {"x": x, "y": y, "w": w, "h": h}


def city_question(env: Env, token: str | None = None, **extra: Any) -> dict[str, Any]:
    resp = create_question(
        env, token, name="Shaharlar", mode="builder", query_spec=env.spec("customers", **COUNT_BY_CITY), **extra
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def shared_collection(env: Env, name: str = "Savdo", groups: dict[str, str] | None = None) -> dict[str, Any]:
    resp = env.post("/collections", {"name": name})
    assert resp.status_code == 201, resp.text
    collection = resp.json()
    if groups:
        perms = [{"group_id": g, "level": level} for g, level in groups.items()]
        assert put(env, f"/collections/{collection['id']}/permissions", {"permissions": perms}).status_code == 200
    return collection


def viewer_in_group(env: Env, email: str = "viewer@smaug.uz") -> tuple[str, str]:
    user = create_user(env.client, env.token, email, "viewer")
    group = env.post("/groups", {"name": f"g-{email}"}).json()
    env.post(f"/groups/{group['id']}/members", {"user_id": user["id"]})
    return login(env.client, email, "user-password-123"), group["id"]


def dashboard(env: Env, token: str | None = None, **body: Any) -> Any:
    return env.post("/dashboards", {"name": "Savdo paneli", **body}, token)


def rows(resp: Any) -> list[list[Any]]:
    assert resp.status_code == 200, resp.text
    return resp.json()["rows"]


# ---------------------------------------------------------------- Kolleksiyalar


def test_personal_collection_is_created_once(env: Env, db: Session) -> None:
    first = env.get("/collections").json()
    second = env.get("/collections").json()
    assert first == second and len(first) == 1
    assert first[0]["is_personal"] is True and first[0]["level"] == "edit"
    assert len(db.scalars(select(Collection).where(Collection.is_personal.is_(True))).all()) == 1

    personal = first[0]["id"]
    assert patch(env, f"/collections/{personal}", {"name": "x"}).status_code == 409
    assert delete(env, f"/collections/{personal}").status_code == 409
    assert (
        env.client.get(f"{API}/collections/{personal}/permissions", headers=auth_header(env.token)).status_code == 409
    )


def test_collection_permissions_and_nesting(env: Env) -> None:
    analyst_token, group = analyst(env, "sql")
    analyst_group = group["id"]
    viewer, viewer_group = viewer_in_group(env)

    assert env.post("/collections", {"name": "Top"}, analyst_token).status_code == 403
    sales = shared_collection(env, groups={analyst_group: "edit", viewer_group: "view"})

    # Ichki kolleksiya ota ruxsatlarini oladi
    child = env.post("/collections", {"name": "Hududlar", "parent_id": sales["id"]}, analyst_token)
    assert child.status_code == 201, child.text
    child_id = child.json()["id"]
    assert {c["name"]: c["level"] for c in env.get("/collections", viewer).json()} == {
        "Savdo": "view",
        "Hududlar": "view",
        "viewer": "edit",
    }
    assert env.post("/collections", {"name": "x", "parent_id": child_id}, viewer).status_code == 403

    # O'z ichiga ko'chirib bo'lmaydi; bo'sh bo'lmagani o'chirilmaydi
    assert patch(env, f"/collections/{sales['id']}", {"parent_id": child_id}).status_code == 422
    assert delete(env, f"/collections/{sales['id']}").status_code == 409
    assert delete(env, f"/collections/{child_id}", viewer).status_code == 403
    assert delete(env, f"/collections/{child_id}", analyst_token).status_code == 204

    # Boshqa foydalanuvchi kolleksiyasi
    other = env.post("/collections", {"name": "Moliya"}).json()
    assert env.get(f"/collections/{other['id']}", viewer).status_code == 404


def test_question_in_personal_collection(env: Env) -> None:
    owner, _ = analyst(env, "sql")
    personal = env.get("/collections", owner).json()[0]["id"]
    question = city_question(env, owner, collection_id=personal)
    stranger, _ = analyst(env, "sql", "stranger@smaug.uz")
    assert env.get(f"/questions/{question['id']}", stranger).status_code == 404
    items = env.get(f"/collections/{personal}", owner).json()
    assert [q["name"] for q in items["questions"]] == ["Shaharlar"]
    # Admin boshqaning shaxsiy kolleksiyasini ro'yxatda ko'rmaydi, lekin ochadi
    assert personal not in [c["id"] for c in env.get("/collections").json()]
    assert env.get(f"/collections/{personal}").status_code == 200


# ---------------------------------------------------------------- Dashboard


def test_dashboard_crud_and_layout(env: Env, db: Session) -> None:
    question = city_question(env)
    resp = dashboard(
        env,
        filters=[DATE_FILTER],
        refresh_interval=5,
        cards=[
            {"card_type": "text", "text": "# Savdo", "layout": layout(0, 0, 12, 1)},
            {
                "card_type": "viz",
                "question_id": question["id"],
                "layout": layout(0, 1),
                "filter_mappings": {"sana": "joined"},
            },
        ],
    )
    assert resp.status_code == 201, resp.text
    board = resp.json()
    assert board["refresh_interval"] == 5 and board["can_edit"] is True
    assert [c["card_type"] for c in board["cards"]] == ["text", "viz"]
    viz = board["cards"][1]
    assert viz["question"]["name"] == "Shaharlar" and "sql" not in viz["question"]
    personal = env.get("/collections").json()[0]["id"]
    assert board["collection_id"] == personal

    # Kartalar to'liq almashtiriladi: id saqlanadi, yo'qlari o'chadi
    new_cards = [{**{k: viz[k] for k in ("id", "card_type", "question_id", "filter_mappings")}, "layout": layout(6, 0)}]
    updated = patch(env, f"/dashboards/{board['id']}", {"cards": new_cards, "name": "Yangi nom"})
    assert updated.status_code == 200, updated.text
    assert [(c["id"], c["layout"]["x"]) for c in updated.json()["cards"]] == [(viz["id"], 6)]

    # Filtr o'chirilsa, ulanishlar ham olib tashlanadi
    cleared = patch(env, f"/dashboards/{board['id']}", {"filters": []}).json()
    assert cleared["filters"] == [] and cleared["cards"][0]["filter_mappings"] == {}

    assert [d["name"] for d in env.get("/dashboards").json()] == ["Yangi nom"]
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "dashboard")))
    assert actions == {"dashboard.created", "dashboard.updated"}
    assert delete(env, f"/dashboards/{board['id']}").status_code == 204
    assert env.get(f"/dashboards/{board['id']}").status_code == 404


@pytest.mark.parametrize(
    ("card", "filters", "message"),
    [
        ({"filter_mappings": {"yoq": "joined"}}, [DATE_FILTER], "Filtr topilmadi"),
        ({"filter_mappings": {"sana": "missing"}}, [DATE_FILTER], "Ustun topilmadi"),
        ({"filter_mappings": {"sana": "city"}}, [DATE_FILTER], "ulab bo'lmaydi"),
        ({"layout": layout(8, 0, 6, 2)}, [], "12"),
        ({"text": "x"}, [], "text"),
    ],
)
def test_invalid_cards(env: Env, card: dict[str, Any], filters: list[Any], message: str) -> None:
    question = city_question(env)
    body = {"card_type": "viz", "question_id": question["id"], "layout": layout(), **card}
    resp = dashboard(env, filters=filters, cards=[body])
    assert resp.status_code == 422, resp.text
    assert message in str(resp.json()["error"])


def test_invalid_filter_definition(env: Env) -> None:
    bad_op = {**CITY_FILTER, "default": {"op": "between", "value": [1, 2]}}
    assert dashboard(env, filters=[bad_op]).status_code == 422
    assert dashboard(env, filters=[DATE_FILTER, DATE_FILTER]).status_code == 422
    assert dashboard(env, filters=[{**DATE_FILTER, "id": "Bo'sh joy"}]).status_code == 422
    assert dashboard(env, refresh_interval=7).status_code == 422


def test_global_filters_apply_to_mapped_cards(env: Env) -> None:
    builder_q = city_question(env)
    sql_q = create_question(env, name="Mijozlar", mode="sql", sql="SELECT name, city, joined FROM customers").json()
    other_q = create_question(
        env, name="Buyurtmalar", mode="builder", query_spec=env.spec("orders", aggregations=[{"func": "count"}])
    ).json()

    filters = [{**DATE_FILTER, "default": {"op": "between", "value": ["2024-01-01", "2024-01-03"]}}, CITY_FILTER]
    sql_card = {
        "card_type": "viz",
        "question_id": sql_q["id"],
        "layout": layout(6, 0),
        "filter_mappings": {"shahar": "city"},
    }
    # SQL savol natijasi hali ochilmagan: ustunlar noma'lum
    early = dashboard(env, filters=filters, cards=[sql_card])
    assert early.status_code == 422 and "natijasini avval" in early.json()["error"]["message"]
    assert env.post(f"/questions/{sql_q['id']}/results").status_code == 200

    board = dashboard(
        env,
        filters=filters,
        cards=[
            {
                "card_type": "viz",
                "question_id": builder_q["id"],
                "layout": layout(),
                "filter_mappings": {"sana": "joined", "shahar": "city"},
            },
            sql_card,
            {"card_type": "viz", "question_id": other_q["id"], "layout": layout(0, 4)},
        ],
    ).json()
    builder_card, sql_card_id, other_card = (c["id"] for c in board["cards"])
    url = f"/dashboards/{board['id']}/cards"

    # Standart qiymat: sana 1-3 yanvar (mijozlar 1, 2, 3)
    assert rows(env.post(f"{url}/{builder_card}/results")) == [["Samarqand", 1], ["Toshkent", 2]]
    # Ikki filtr birga; SQL karta faqat shahar filtriga ulangan
    both = {"filters": {"shahar": {"op": "in", "value": ["Toshkent"]}}}
    assert rows(env.post(f"{url}/{builder_card}/results", both)) == [["Toshkent", 2]]
    assert sorted(r[0] for r in rows(env.post(f"{url}/{sql_card_id}/results", both))) == [
        "Mijoz 1",
        "Mijoz 3",
        "Mijoz 5",
    ]
    # null: filtr o'chirilgan; ulanmagan karta filtrdan ta'sirlanmaydi
    off = {"filters": {"sana": None}}
    assert rows(env.post(f"{url}/{builder_card}/results", off)) == [["Samarqand", 2], ["Toshkent", 3]]
    assert rows(env.post(f"{url}/{other_card}/results", both)) == [[5]]

    wrong_op = env.post(f"{url}/{builder_card}/results", {"filters": {"shahar": {"op": "gt", "value": 1}}})
    assert wrong_op.status_code == 422
    unknown = env.post(f"{url}/{builder_card}/results", {"filters": {"yoq": None}})
    assert unknown.status_code == 422
    assert env.post(f"{url}/{uuid.uuid4()}/results").status_code == 404

    values = env.get(f"/dashboards/{board['id']}/filters/shahar/values").json()
    assert values["values"] == ["Samarqand", "Toshkent"]
    assert env.get(f"/dashboards/{board['id']}/filters/yoq/values").status_code == 404


def test_viewer_sees_only_permitted_dashboards(env: Env, db: Session) -> None:
    viewer, viewer_group = viewer_in_group(env)
    sales = shared_collection(env, groups={viewer_group: "view"})
    hidden = shared_collection(env, "Moliya")
    question = city_question(env)  # savol hech qaysi kolleksiyada emas, viewer uni to'g'ridan ko'rmaydi
    card = {"card_type": "viz", "question_id": question["id"], "layout": layout()}
    board = dashboard(env, collection_id=sales["id"], cards=[card]).json()
    secret = dashboard(env, name="Maxfiy", collection_id=hidden["id"], cards=[card]).json()

    assert [d["name"] for d in env.get("/dashboards", viewer).json()] == ["Savdo paneli"]
    seen = env.get(f"/dashboards/{board['id']}", viewer).json()
    assert seen["can_edit"] is False
    result = env.post(f"/dashboards/{board['id']}/cards/{seen['cards'][0]['id']}/results", token=viewer)
    assert rows(result) == [["Samarqand", 2], ["Toshkent", 3]] and result.json()["sql"] is None

    assert env.get(f"/dashboards/{secret['id']}", viewer).status_code == 404
    assert (
        env.post(f"/dashboards/{secret['id']}/cards/{secret['cards'][0]['id']}/results", token=viewer).status_code
        == 404
    )
    assert patch(env, f"/dashboards/{board['id']}", {"name": "x"}, viewer).status_code == 403
    assert dashboard(env, viewer).status_code == 403
    assert env.get(f"/questions/{question['id']}", viewer).status_code == 404
    sql = {"data_source_id": env.ds["id"], "mode": "sql", "sql": "SELECT 1"}
    assert env.post("/query/run", sql, viewer).status_code == 403


def test_editor_cannot_add_question_they_cannot_see(env: Env) -> None:
    owner, _ = analyst(env, "sql")
    hidden_question = city_question(env, owner)
    editor, editor_group = analyst(env, "sql", "editor@smaug.uz")
    sales = shared_collection(env, groups={editor_group["id"]: "edit"})
    card = {"card_type": "viz", "question_id": hidden_question["id"], "layout": layout()}
    assert dashboard(env, editor, collection_id=sales["id"], cards=[card]).status_code == 404
    # Ko'ra olmaydigan kolleksiyaga dashboard yaratib bo'lmaydi
    other = shared_collection(env, "Moliya")
    assert dashboard(env, editor, collection_id=other["id"]).status_code == 404


def test_deleted_question_leaves_empty_card(env: Env) -> None:
    question = city_question(env)
    board = dashboard(env, cards=[{"card_type": "viz", "question_id": question["id"], "layout": layout()}]).json()
    assert delete(env, f"/questions/{question['id']}").status_code == 204
    card = env.get(f"/dashboards/{board['id']}").json()["cards"][0]
    assert card["question_id"] is None and card["question"] is None
    assert env.post(f"/dashboards/{board['id']}/cards/{card['id']}/results").status_code == 404
    # Boshqa o'zgarishlar shu kartani buzmaydi
    assert patch(env, f"/dashboards/{board['id']}", {"filters": [DATE_FILTER]}).status_code == 200


# ---------------------------------------------------------------- Eksport


def test_export_question_csv_and_xlsx(env: Env, db: Session) -> None:
    question = city_question(env)
    resp = env.get(f"/questions/{question['id']}/export?format=csv")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    assert 'filename="Shaharlar.csv"' in resp.headers["content-disposition"]
    assert resp.content.startswith(b"\xef\xbb\xbf")
    assert list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig")))) == [
        ["city", "count"],
        ["Samarqand", "2"],
        ["Toshkent", "3"],
    ]

    xlsx = env.get(f"/questions/{question['id']}/export?format=xlsx")
    assert xlsx.status_code == 200
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    assert sheet is not None
    assert [list(r) for r in sheet.iter_rows(values_only=True)] == [
        ["city", "count"],
        ["Samarqand", 2],
        ["Toshkent", 3],
    ]

    assert env.get(f"/questions/{question['id']}/export?format=pdf").status_code == 422
    exported = db.scalars(select(AuditLog).where(AuditLog.action == "question.exported")).all()
    assert [(a.details["format"], a.details["rows"]) for a in exported] == [("csv", 2), ("xlsx", 2)]


def test_export_card_with_filters_and_dates(env: Env) -> None:
    spec = env.spec("customers", columns=["name", "joined"], order_by=[{"by": "name"}])
    question = create_question(env, name="Mijozlar", mode="builder", query_spec=spec)
    assert question.status_code == 201, question.text
    qid = question.json()["id"]
    card = {"card_type": "viz", "question_id": qid, "layout": layout(), "filter_mappings": {"sana": "joined"}}
    board = dashboard(env, filters=[DATE_FILTER], cards=[card]).json()
    url = f"/dashboards/{board['id']}/cards/{board['cards'][0]['id']}/export"

    flt = '{"sana": {"op": "between", "value": ["2024-01-02", "2024-01-03"]}}'
    resp = env.client.get(f"{API}{url}", params={"format": "xlsx", "filters": flt}, headers=auth_header(env.token))
    assert resp.status_code == 200, resp.text
    sheet = load_workbook(io.BytesIO(resp.content)).active
    assert sheet is not None
    values = [list(r) for r in sheet.iter_rows(values_only=True)]
    assert [v[0] for v in values] == ["name", "Mijoz 2", "Mijoz 3"]
    assert values[1][1].date().isoformat() == "2024-01-02"  # sana Excel sanasi sifatida
    bad = env.client.get(f"{API}{url}", params={"filters": "{bad"}, headers=auth_header(env.token))
    assert bad.status_code == 422


def test_export_blocks_formula_injection() -> None:
    result = RunOut(
        execution_id=uuid.uuid4(),
        columns=[ResultColumn(name="a", type="string"), ResultColumn(name="b", type="number")],
        rows=[['=HYPERLINK("http://x")', -5], ["+1", None]],
        row_count=2,
        truncated=False,
        duration_ms=1,
        cached=False,
        sql=None,
        suggested_viz="table",
    )
    assert to_csv(result).decode("utf-8-sig").splitlines() == ["a,b", '"\'=HYPERLINK(""http://x"")",-5', "'+1,"]

    from app.questions.export import to_xlsx

    sheet = load_workbook(io.BytesIO(to_xlsx(result))).active
    assert sheet is not None
    cell = sheet["A2"]
    assert cell.data_type == "s" and cell.value == '=HYPERLINK("http://x")'
    assert sheet["B2"].value == -5


def test_content_disposition_keeps_unicode_name() -> None:
    header = content_disposition('Savdo "2024" / Тошкент', "csv")
    assert header.startswith('attachment; filename="Savdo _2024.csv"')
    assert "filename*=UTF-8''Savdo%20_2024_%20_%20%D0%A2" in header


# ---------------------------------------------------------------- Qidiruv


def test_search(env: Env) -> None:
    viewer, viewer_group = viewer_in_group(env)
    sales = shared_collection(env, "Savdo hisobotlari", groups={viewer_group: "view"})
    city_question(env, collection_id=sales["id"])
    dashboard(env, name="Savdo paneli", collection_id=sales["id"])
    dashboard(env, name="Savdo maxfiy")  # admin shaxsiy kolleksiyasida

    admin_found = [(i["type"], i["name"]) for i in env.get("/search?q=savdo").json()]
    assert admin_found == [
        ("collection", "Savdo hisobotlari"),
        ("dashboard", "Savdo maxfiy"),
        ("dashboard", "Savdo paneli"),
    ]
    viewer_found = [(i["type"], i["name"]) for i in env.get("/search?q=SAV", viewer).json()]
    assert viewer_found == [("collection", "Savdo hisobotlari"), ("dashboard", "Savdo paneli")]
    assert [i["name"] for i in env.get("/search?q=shahar", viewer).json()] == ["Shaharlar"]
    assert env.get("/search?q=").status_code == 422
