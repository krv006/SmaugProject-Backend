import json
import logging
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import log_parser
from app.core.logs import JsonFormatter
from app.main import create_app
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, API, auth_header


def _requests(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.getMessage() == "request"]


def test_json_formatter_outputs_one_json_line() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("app.test", logging.ERROR, __file__, 1, "xato: %s", ("a",), sys.exc_info())
    record.status = 500

    line = JsonFormatter().format(record)

    assert "\n" not in line
    entry = json.loads(line)
    assert entry["level"] == "ERROR"
    assert entry["logger"] == "app.test"
    assert entry["msg"] == "xato: a"
    assert entry["status"] == 500
    assert "ValueError: boom" in entry["exc"]
    assert entry["ts"].endswith("+00:00")


def test_request_is_logged_without_query_string(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        resp = client.get(f"{API}/setup/status?secret=abc")

    (record,) = _requests(caplog)
    assert (record.method, record.path, record.status) == ("GET", f"{API}/setup/status", 200)
    assert record.ip == "testclient"
    assert record.user_id is None
    assert record.duration_ms >= 0
    assert resp.headers["X-Request-ID"] == record.request_id


def test_request_log_has_user_and_no_secrets(
    client: TestClient, admin_token: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        client.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        client.cookies.clear()
        me = client.get(f"{API}/me", headers=auth_header(admin_token))

    assert _requests(caplog)[-1].user_id == me.json()["id"]
    dumped = "".join(JsonFormatter().format(r) for r in caplog.records)
    assert ADMIN_PASSWORD not in dumped
    assert admin_token not in dumped


def test_unhandled_error_is_logged_and_returns_standard_body(caplog: pytest.LogCaptureFixture) -> None:
    app = create_app()

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("ichki tafsilot")

    with caplog.at_level(logging.INFO), TestClient(app) as c:
        resp = c.get("/boom")

    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "ichki tafsilot" not in resp.text
    (error,) = [r for r in caplog.records if r.getMessage() == "unhandled_error"]
    assert error.exc_info is not None
    assert _requests(caplog)[-1].status == 500


# ---------------------------------------------------------------- Parser

_UUID = "3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b90"


def _line(**fields: object) -> str:
    base = {"ts": "2026-12-13T10:00:00+00:00", "level": "INFO", "logger": "app.request", "msg": "request"}
    return json.dumps(base | fields)


LINES = [
    "INFO  [alembic.runtime.migration] oddiy matn",
    "api-1  | " + _line(method="GET", path=f"/api/v1/users/{_UUID}", status=200, duration_ms=10, ip="1.1.1.1"),
    _line(method="GET", path="/api/v1/users/7", status=200, duration_ms=30, ip="1.1.1.1"),
    _line(method="POST", path="/api/v1/auth/login", status=401, duration_ms=50, ip="6.6.6.6"),
    _line(method="POST", path="/api/v1/auth/login", status=429, duration_ms=1, ip="6.6.6.6"),
    _line(level="ERROR", msg="unhandled_error", ts="2026-12-14T00:00:00+00:00"),
    '{"buzilgan json',
    "",
]


def test_parse_line_accepts_docker_prefix_and_rejects_text() -> None:
    assert log_parser.parse_line(LINES[0]) is None
    assert log_parser.parse_line(LINES[1])["status"] == 200
    assert log_parser.parse_line(LINES[6]) is None


def test_summary() -> None:
    entries = [e for e in map(log_parser.parse_line, LINES) if e]

    summary = log_parser.summarize(entries)

    assert summary["requests"] == 4
    assert summary["errors"] == 1
    assert summary["status"] == {"2xx": 2, "4xx": 2}
    assert summary["auth_failures_by_ip"] == {"6.6.6.6": 2}
    users = next(p for p in summary["slowest_paths"] if p["path"] == "GET /api/v1/users/{id}")
    assert (users["count"], users["avg_ms"], users["max_ms"]) == (2, 20.0, 30)


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--status", "401"], 1),
        (["--status", "4xx"], 2),
        (["--level", "error"], 1),
        (["--ip", "1.1.1.1"], 2),
        (["--path", "auth"], 2),
        (["--min-ms", "30"], 2),
        (["--since", "2026-12-13T12:00:00"], 1),
    ],
)
def test_cli_filters(tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], expected: int) -> None:
    log_file = tmp_path / "app.log"
    log_file.write_text("\n".join(LINES), encoding="utf-8")

    assert log_parser.main([str(log_file), "--show", *args]) == 0

    assert len(capsys.readouterr().out.splitlines()) == expected


def test_cli_json_summary_counts_skipped_lines(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log_file = tmp_path / "app.log"
    log_file.write_text("\n".join(LINES), encoding="utf-8")

    assert log_parser.main([str(log_file), "--json"]) == 0

    summary = json.loads(capsys.readouterr().out)
    assert summary["entries"] == 5
    assert summary["skipped"] == 2
