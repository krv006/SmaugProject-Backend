"""So'rovni manbada (SQL baza yoki DuckDB) bajarish: timeout, to'xtatish va qatorlar limiti.

Har bir so'rov yonida kuzatuvchi oqim ishlaydi: muddat tugasa yoki to'xtatish bayrog'i paydo bo'lsa,
shu jarayondagi ulanishni uzadi. Bayroq Redis'da, shuning uchun "To'xtatish" boshqa uvicorn worker'ga
tushsa ham ishlaydi. Tranzaksiya hech qachon commit qilinmaydi.
"""

import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import Engine, event
from sqlalchemy.sql import Select, TextClause

from app.core.config import settings
from app.core.values import to_jsonable
from app.datasources.drivers import classify_error
from app.files import storage
from app.query.store import store

log = logging.getLogger(__name__)

CANCEL_TTL = 600
_POLL_SECONDS = 0.2
_TIMEOUT_MARKERS = ("statement timeout", "maximum statement execution time", "query timeout expired", "read timed out")


@dataclass
class Rows:
    columns: list[str]
    types: list[str]
    rows: list[list[Any]]
    truncated: bool


class QueryExecutionError(Exception):
    """reason: timeout / cancelled / failed."""

    def __init__(self, reason: str, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.detail = detail


def _cancel_key(execution_id: uuid.UUID) -> str:
    return f"query:cancel:{execution_id}"


def request_cancel(execution_id: uuid.UUID) -> None:
    store.set(_cancel_key(execution_id), b"1", CANCEL_TTL)


class _Watchdog:
    def __init__(self, execution_id: uuid.UUID, timeout: float) -> None:
        self.execution_id = execution_id
        self.deadline = time.monotonic() + timeout
        self.reason: str | None = None
        self.interrupt: Callable[[], None] | None = None
        self._done = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._done.wait(_POLL_SECONDS):
            if self.reason is None:
                if time.monotonic() > self.deadline:
                    self.reason = "timeout"
                elif store.get(_cancel_key(self.execution_id)):
                    self.reason = "cancelled"
            # So'rov hali boshlanmagan bo'lishi mumkin, shuning uchun tugaguncha takrorlanadi
            if self.reason and self.interrupt and not self._done.is_set():
                try:
                    self.interrupt()
                except Exception:  # noqa: BLE001 - so'rov allaqachon tugagan bo'lishi mumkin
                    log.warning("So'rovni to'xtatib bo'lmadi")

    def __enter__(self) -> "_Watchdog":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._done.set()
        self._thread.join(timeout=5)


def _error(watch: _Watchdog, exc: Exception) -> QueryExecutionError:
    if watch.reason == "cancelled":
        return QueryExecutionError("cancelled", "So'rov to'xtatildi")
    raw = str(getattr(exc, "orig", None) or exc)
    if watch.reason == "timeout" or any(marker in raw.lower() for marker in _TIMEOUT_MARKERS):
        return QueryExecutionError("timeout", "So'rov vaqti tugadi")
    classified = classify_error(exc)
    # Ulanish xatosi emas (masalan, sintaksis yoki yo'q ustun): umumiy xabar, tafsilotda baza matni
    message = classified.message if classified.reason in ("auth_failed", "port_closed", "host_not_found") else None
    return QueryExecutionError("failed", message or "So'rovni bajarishda xato", raw[:500])


def _value_type(value: Any) -> str:
    from datetime import date, datetime
    from decimal import Decimal

    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float | Decimal):
        return "number"
    if isinstance(value, datetime):
        return "datetime"
    if isinstance(value, date):
        return "date"
    if isinstance(value, str):
        return "string"
    return "other"


def _collect(names: list[str], fetched: list[Any], max_rows: int) -> Rows:
    truncated = len(fetched) > max_rows
    fetched = fetched[:max_rows]
    types = [_value_type(next((row[i] for row in fetched if row[i] is not None), None)) for i in range(len(names))]
    return Rows(names, types, [[to_jsonable(v) for v in row] for row in fetched], truncated)


def _interrupter(engine: Engine, conn: Any, cursors: list[Any]) -> Callable[[], None]:
    dialect = engine.dialect.name
    dbapi = conn.connection.dbapi_connection
    if dialect == "postgresql":
        return dbapi.cancel
    if dialect == "sqlite":
        return dbapi.interrupt
    if dialect == "mysql":
        thread_id = int(dbapi.thread_id())

        def kill() -> None:
            with engine.connect() as other:
                other.exec_driver_sql(f"KILL QUERY {thread_id}")

        return kill

    def cancel_cursor() -> None:  # pyodbc
        if cursors:
            cursors[-1].cancel()

    return cancel_cursor


def run_on_engine(
    engine: Engine,
    statement: str | Select | TextClause,
    *,
    execution_id: uuid.UUID,
    timeout: int,
    max_rows: int,
) -> Rows:
    """statement: tekshirilgan SQL matni, query builder Select'i yoki teglari bind parametr bo'lgan SQL."""
    with _Watchdog(execution_id, timeout) as watch:
        try:
            with engine.connect() as conn:
                cursors: list[Any] = []

                def remember(_conn: Any, cursor: Any, *_args: Any) -> None:
                    cursors.append(cursor)

                event.listen(conn, "before_cursor_execute", remember)
                watch.interrupt = _interrupter(engine, conn, cursors)
                try:
                    if watch.reason:
                        raise _error(watch, RuntimeError())
                    streaming = conn.execution_options(stream_results=True)
                    if isinstance(statement, str):
                        # no_parameters: matndagi % belgisi parametr deb o'qilmaydi
                        result = streaming.execution_options(no_parameters=True).exec_driver_sql(statement)
                    else:
                        result = streaming.execute(statement)
                    names = list(result.keys())
                    fetched = list(result.fetchmany(max_rows + 1))
                    result.close()
                finally:
                    watch.interrupt = None
                    conn.rollback()
        except QueryExecutionError:
            raise
        except Exception as exc:  # noqa: BLE001 - drayver xatolari bitta turga keltiriladi
            raise _error(watch, exc) from exc
    return _collect(names, fetched, max_rows)


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _open_sandbox(tables: dict[str, Path]) -> duckdb.DuckDBPyConnection:
    """Faqat kerakli jadvallar ulanadi, keyin fayl tizimi va tarmoqqa kirish butunlay yopiladi."""
    temp_dir = storage.storage_root() / "duckdb" / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    try:
        con.execute("CREATE SCHEMA files")
        for index, (name, path) in enumerate(tables.items()):
            con.execute(f"ATTACH {_literal(str(path))} AS f{index} (READ_ONLY)")
            con.execute(f"CREATE VIEW files.{_quote(name)} AS SELECT * FROM f{index}.{storage.DUCKDB_TABLE}")
        con.execute(f"SET temp_directory = {_literal(str(temp_dir))}")
        con.execute(f"SET memory_limit = {_literal(settings.DUCKDB_MEMORY_LIMIT)}")
        con.execute(f"SET threads = {int(settings.DUCKDB_THREADS)}")
        con.execute("SET search_path = 'files'")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
    except Exception:
        con.close()
        raise
    return con


def run_on_files(
    sql: str,
    params: list[Any],
    tables: dict[str, Path],
    *,
    execution_id: uuid.UUID,
    timeout: int,
    max_rows: int,
) -> Rows:
    with _Watchdog(execution_id, timeout) as watch:
        try:
            con = _open_sandbox(tables)
            try:
                watch.interrupt = con.interrupt
                if watch.reason:
                    raise _error(watch, RuntimeError())
                cursor = con.execute(sql, params) if params else con.execute(sql)
                names = [d[0] for d in cursor.description]
                fetched = cursor.fetchmany(max_rows + 1)
            finally:
                watch.interrupt = None
                con.close()
        except QueryExecutionError:
            raise
        except Exception as exc:  # noqa: BLE001
            error = _error(watch, exc)
            if error.reason == "failed":
                # DuckDB xatosida server yo'llari bo'lishi mumkin
                detail = (error.detail or "").replace(str(storage.storage_root()), "<storage>")
                error = QueryExecutionError("failed", "So'rovni bajarishda xato", detail)
            raise error from exc
    return _collect(names, fetched, max_rows)
