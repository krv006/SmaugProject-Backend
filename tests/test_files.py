"""Fayl yuklash: CSV/XLSX, tozalash qoidalari, import, replace/append, o'chirish."""

import io
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.core.config import settings
from app.files import storage
from app.files.parse import ColumnType, clean_names, detect_encoding, detect_type, parse_datetime, parse_number
from tests.conftest import API, auth_header, create_user, login

CP1251_CSV = (
    "Mahsulot nomi;Summa;Sana;Faol\n"
    "Олма;1 250 000,50;01.02.2024;ha\n"
    "Нок;300;15.03.2024;yo'q\n"
    ";;;\n"
    "Узум;noma'lum;20.04.2024;ha\n"
).encode("cp1251")


def upload(client: TestClient, token: str, name: str, content: bytes) -> Any:
    return client.post(f"{API}/files/upload", files={"file": (name, content)}, headers=auth_header(token))


def run_import(client: TestClient, token: str, file_id: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    resp = client.post(f"{API}/files/{file_id}/import", json=body, headers=auth_header(token))
    assert resp.status_code == 202, resp.text
    return resp.json()["jobs"]


def job_of(client: TestClient, token: str, job_id: str) -> dict[str, Any]:
    return client.get(f"{API}/jobs/{job_id}", headers=auth_header(token)).json()


def xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Savdo"
    ws.append(["Hudud", "Oy", "Summa"])
    ws.append(["Toshkent", datetime(2024, 1, 1), 100])
    ws.append([None, datetime(2024, 2, 1), 200])
    ws.append(["Samarqand", datetime(2024, 1, 1), 50.5])
    ws.merge_cells("A2:A3")  # birlashtirilgan katak: A3 ham "Toshkent" bo'lishi kerak
    ombor = wb.create_sheet("Ombor")
    ombor.append(["Mahsulot", "Qoldiq"])
    ombor.append(["Olma", 10])
    bosh = wb.create_sheet("Izoh")
    bosh.append(["Bu varaq import qilinmaydi"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_csv_cp1251_full_flow(client: TestClient, admin_token: str, db: Session) -> None:
    resp = upload(client, admin_token, "../../Savdo hisobot.csv", CP1251_CSV)
    assert resp.status_code == 201, resp.text
    uploaded = resp.json()
    assert uploaded["original_name"] == "Savdo hisobot.csv"
    assert uploaded["status"] == "uploaded"

    info = client.get(f"{API}/files/{uploaded['id']}/inspect", headers=auth_header(admin_token)).json()
    assert info["encoding"] == "cp1251"
    assert info["delimiter"] == ";"
    columns = {c["name"]: c for c in info["columns"]}
    assert list(columns) == ["mahsulot_nomi", "summa", "sana", "faol"]
    assert columns["summa"]["type"] == "text"  # 3 tadan 1 tasi son emas: 95% dan kam
    assert columns["sana"]["type"] == "date" and columns["sana"]["date_format"] == "DD.MM.YYYY"
    assert columns["faol"]["type"] == "boolean"
    assert info["rows"][0][0] == "Олма"
    assert len(info["rows"]) == 3  # bo'sh qator tashlandi

    cols = [{**c, "type": "number"} if c["name"] == "summa" else c for c in info["columns"]]
    jobs = run_import(client, admin_token, uploaded["id"], {"sheets": [{"columns": cols}]})
    assert jobs[0]["table_name"] == "savdo_hisobot"
    job = job_of(client, admin_token, jobs[0]["job_id"])
    assert job["status"] == "success", job

    ready = client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()
    assert ready["status"] == "ready"
    assert ready["row_count"] == 3
    assert ready["warnings"][0]["code"] == "values_not_parsed"
    assert ready["warnings"][0]["column"] == "summa" and ready["warnings"][0]["count"] == 1

    preview = client.get(f"{API}/tables/{ready['table_id']}/preview", headers=auth_header(admin_token)).json()
    by_name = {c["name"]: c for c in preview["columns"]}
    assert by_name["summa"]["semantic_type"] == "number"
    assert by_name["summa"]["db_type"] == "DOUBLE"
    assert preview["rows"][0] == ["Олма", 1250000.5, "2024-02-01", True]
    assert preview["rows"][2][1] is None

    # Fayllar manbasi data browser'da ko'rinadi
    sources = client.get(f"{API}/data-sources", headers=auth_header(admin_token)).json()
    files_source = next(s for s in sources if s["engine"] == "files")
    tree = client.get(f"{API}/data-sources/{files_source['id']}/schema", headers=auth_header(admin_token)).json()
    assert [t["name"] for s in tree["schemas"] for t in s["tables"]] == ["savdo_hisobot"]

    actions = set(db.scalars(select(AuditLog.action)))
    assert {"file.uploaded", "file.import_requested"} <= actions


def test_xlsx_sheets_and_merged_cells(client: TestClient, admin_token: str) -> None:
    uploaded = upload(client, admin_token, "hisobot.xlsx", xlsx_bytes()).json()
    info = client.get(f"{API}/files/{uploaded['id']}/inspect", headers=auth_header(admin_token)).json()
    assert info["sheets"] == ["Savdo", "Ombor", "Izoh"]
    assert info["sheet"] == "Savdo"
    types = {c["name"]: c["type"] for c in info["columns"]}
    assert types == {"hudud": "text", "oy": "date", "summa": "number"}

    jobs = run_import(client, admin_token, uploaded["id"], {"sheets": [{"sheet": "Savdo"}, {"sheet": "Ombor"}]})
    assert [j["table_name"] for j in jobs] == ["hisobot_savdo", "hisobot_ombor"]
    assert len({j["file_id"] for j in jobs}) == 2
    for j in jobs:
        assert job_of(client, admin_token, j["job_id"])["status"] == "success"

    savdo = client.get(f"{API}/files/{jobs[0]['file_id']}", headers=auth_header(admin_token)).json()
    preview = client.get(f"{API}/tables/{savdo['table_id']}/preview", headers=auth_header(admin_token)).json()
    assert [r[0] for r in preview["rows"]] == ["Toshkent", "Toshkent", "Samarqand"]
    assert preview["rows"][0][1] == "2024-01-01"
    assert {c["name"]: c["db_type"] for c in preview["columns"]}["summa"] == "DOUBLE"
    hudud = next(c for c in preview["columns"] if c["name"] == "hudud")
    assert hudud["semantic_type"] == "category"
    values = client.get(f"{API}/columns/{hudud['id']}/values", headers=auth_header(admin_token)).json()
    assert values["values"] == ["Samarqand", "Toshkent"]


def test_replace_and_append(client: TestClient, admin_token: str) -> None:
    csv_v1 = b"id,name\n1,a\n2,b\n"
    uploaded = upload(client, admin_token, "list.csv", csv_v1).json()
    job = run_import(client, admin_token, uploaded["id"], {"sheets": [{}]})[0]
    assert job_of(client, admin_token, job["job_id"])["status"] == "success"
    table_id = client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()["table_id"]

    # Ustunlar mos kelmasa: vazifa xato bilan tugaydi, jadval o'zgarmaydi
    resp = client.post(
        f"{API}/files/{uploaded['id']}/replace",
        files={"file": ("list.csv", b"id,title\n1,x\n")},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 202
    failed = job_of(client, admin_token, resp.json()["job_id"])
    assert failed["status"] == "failed"
    assert failed["result"]["details"] == {"missing": ["name"], "extra": ["title"]}
    current = client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()
    assert current["status"] == "ready" and current["row_count"] == 2

    resp = client.post(
        f"{API}/files/{uploaded['id']}/append",
        files={"file": ("more.csv", b"name,id\nc,3.5\n")},
        headers=auth_header(admin_token),
    )
    assert job_of(client, admin_token, resp.json()["job_id"])["status"] == "success"
    preview = client.get(f"{API}/tables/{table_id}/preview", headers=auth_header(admin_token)).json()
    assert preview["rows"] == [[1, "a"], [2, "b"], [3.5, "c"]]  # BIGINT -> DOUBLE
    assert client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()["row_count"] == 3

    resp = client.post(
        f"{API}/files/{uploaded['id']}/replace",
        files={"file": ("list.csv", b"id,name\n9,z\n")},
        headers=auth_header(admin_token),
    )
    assert job_of(client, admin_token, resp.json()["job_id"])["status"] == "success"
    preview = client.get(f"{API}/tables/{table_id}/preview", headers=auth_header(admin_token)).json()
    assert preview["rows"] == [[9, "z"]]
    # Jadval id'si o'zgarmaydi: bog'langan grafiklar ishlashda davom etadi
    assert client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()["table_id"] == table_id


def test_delete_file_removes_table_and_storage(client: TestClient, admin_token: str) -> None:
    uploaded = upload(client, admin_token, "x.csv", b"a,b\n1,2\n").json()
    run_import(client, admin_token, uploaded["id"], {"sheets": [{}]})
    table_id = client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).json()["table_id"]
    file_id = uuid.UUID(uploaded["id"])
    assert storage.duckdb_path(file_id).exists()

    assert client.delete(f"{API}/files/{uploaded['id']}", headers=auth_header(admin_token)).status_code == 204
    assert not storage.duckdb_path(file_id).exists()
    assert not storage.upload_dir(file_id).exists()
    assert client.get(f"{API}/tables/{table_id}/preview", headers=auth_header(admin_token)).status_code == 404


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("data.txt", b"a,b\n", "Faqat"),
        ("macro.xlsx", b"not a zip", "XLSX"),
        ("old.xls", b"a,b\n1,2\n", "XLS"),
        ("bin.csv", b"a\x00b\x00c", "CSV"),
        ("empty.csv", b"", "bo'sh"),
    ],
)
def test_rejected_uploads(client: TestClient, admin_token: str, name: str, content: bytes, message: str) -> None:
    resp = upload(client, admin_token, name, content)
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "FILE_PARSE_ERROR"
    assert message in resp.json()["error"]["message"]


def test_xlsm_macros_rejected(client: TestClient, admin_token: str) -> None:
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes())) as src, zipfile.ZipFile(buf, "w") as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        dst.writestr("xl/vbaProject.bin", b"macro")
    resp = upload(client, admin_token, "renamed.xlsx", buf.getvalue())
    assert resp.status_code == 422
    assert "Makros" in resp.json()["error"]["message"]


def test_file_too_large(client: TestClient, admin_token: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "FILE_MAX_MB", 1)
    resp = upload(client, admin_token, "big.csv", b"a\n" + b"1\n" * 600_000)
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"
    assert not any((storage.storage_root() / "uploads").glob("*/*"))


def test_permissions(client: TestClient, admin_token: str) -> None:
    create_user(client, admin_token, "viewer@smaug.uz", "viewer")
    viewer = login(client, "viewer@smaug.uz", "user-password-123")
    assert upload(client, viewer, "a.csv", b"a\n1\n").status_code == 403

    create_user(client, admin_token, "a1@smaug.uz", "analyst")
    create_user(client, admin_token, "a2@smaug.uz", "analyst")
    first = login(client, "a1@smaug.uz", "user-password-123")
    second = login(client, "a2@smaug.uz", "user-password-123")
    uploaded = upload(client, first, "a.csv", b"a\n1\n").json()
    # Boshqa analyst ko'radi, lekin o'zgartira olmaydi
    assert client.get(f"{API}/files/{uploaded['id']}", headers=auth_header(second)).status_code == 200
    assert client.delete(f"{API}/files/{uploaded['id']}", headers=auth_header(second)).status_code == 403
    resp = client.post(f"{API}/files/{uploaded['id']}/import", json={"sheets": [{}]}, headers=auth_header(second))
    assert resp.status_code == 403
    job = run_import(client, first, uploaded["id"], {"sheets": [{}]})[0]
    assert client.get(f"{API}/jobs/{job['job_id']}", headers=auth_header(second)).status_code == 404
    # Qayta import qilib bo'lmaydi
    resp = client.post(f"{API}/files/{uploaded['id']}/import", json={"sheets": [{}]}, headers=auth_header(first))
    assert resp.status_code == 409


def test_unique_table_names(client: TestClient, admin_token: str) -> None:
    names = []
    for _ in range(2):
        uploaded = upload(client, admin_token, "Hisobot.csv", b"a\n1\n").json()
        names.append(run_import(client, admin_token, uploaded["id"], {"sheets": [{}]})[0]["table_name"])
    assert names == ["hisobot", "hisobot_2"]


# ---------------------------------------------------------------- Tozalash qoidalari


def test_clean_names() -> None:
    assert clean_names(["Mahsulot nomi", "Summa", "summa", None, "", "2024 yil", "Сумма (сўм)"]) == [
        "mahsulot_nomi",
        "summa",
        "summa_2",
        "column_4",
        "column_5",
        "c_2024_yil",
        "сумма_сўм",
    ]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1 250 000,50", 1250000.5),
        ("1 250", 1250),
        ("1,250,000", 1250000),
        ("1.250.000", 1250000),
        ("1.250,75", 1250.75),
        ("1,250.75", 1250.75),
        ("12,5", 12.5),
        ("-3", -3),
        ("abc", None),
        (7, 7),
    ],
)
def test_parse_number(raw: Any, expected: Any) -> None:
    assert parse_number(raw) == expected


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Mahsulot;Summa\nОлма;1\nНок;2\n".encode("cp1251"), "cp1251"),
        ("Ўзбекистон;Тошкент\n".encode("cp1251"), "cp1251"),
        (b"name,city\nAli,Toshkent\n", "utf-8"),
        ("nom;shahar\nОлма;Тошкент\n".encode("utf-8-sig"), "utf-8-sig"),
    ],
)
def test_detect_encoding(tmp_path: Path, content: bytes, expected: str) -> None:
    path = tmp_path / "x.csv"
    path.write_bytes(content)
    assert detect_encoding(path) == expected


def test_latin_accents_are_not_cyrillic(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    path.write_bytes("name,city\nRené,Café\nJosé,Bogotá\n".encode("cp1252"))
    assert detect_encoding(path) != "cp1251"


def test_dates() -> None:
    assert parse_datetime(45291, None) == datetime(2023, 12, 31)  # Excel seriya sanasi
    assert parse_datetime("31.12.2023", "DD.MM.YYYY") == datetime(2023, 12, 31)
    assert parse_datetime("12/31/2023 10:30", "MM/DD/YYYY") == datetime(2023, 12, 31, 10, 30)
    assert parse_datetime("2023-12-31T10:30:00", None) == datetime(2023, 12, 31, 10, 30)
    assert parse_datetime("31.12.2023", "YYYY-MM-DD") is None
    assert parse_datetime(date(2024, 1, 2), None) == datetime(2024, 1, 2)


def test_detect_type() -> None:
    assert detect_type(["1", "2,5", None, ""]) == (ColumnType.NUMBER, None)
    assert detect_type(["ha", "yo'q", "HA"]) == (ColumnType.BOOLEAN, None)
    assert detect_type(["2024-01-01", "2024-02-01"]) == (ColumnType.DATE, "YYYY-MM-DD")
    assert detect_type(["01.01.2024 10:00", "02.01.2024 11:30"]) == (ColumnType.DATETIME, "DD.MM.YYYY")
    assert detect_type(["abc", "1"]) == (ColumnType.TEXT, None)
