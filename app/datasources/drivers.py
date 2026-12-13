"""Tashqi SQL bazalarga ulanish: URL, engine keshi, ulanishni tekshirish va read-only tekshiruvi.

Drayverlar sinxron (TZ): PostgreSQL - psycopg, MySQL/MariaDB - PyMySQL, MSSQL - pyodbc + ODBC Driver 18.
Ulanishning o'zida ham yozish bloklanadi (PostgreSQL va MySQL'da sessiya read-only), lekin asosiy
himoya baribir mijoz bazasidagi read-only foydalanuvchi.
"""

import json
import re
import ssl
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import URL, Engine, create_engine, event, text
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.crypto import decrypt
from app.datasources.models import DataSource, SourceEngine

DEFAULT_PORTS = {SourceEngine.POSTGRES: 5432, SourceEngine.MYSQL: 3306, SourceEngine.MSSQL: 1433}
MSSQL_DRIVER = "ODBC Driver 18 for SQL Server"

DEFAULT_OPTIONS: dict[str, Any] = {
    "ssl_mode": "disabled",  # disabled / require / verify
    "timeout_seconds": 60,
    "max_rows": 10_000,
    "pool_size": 5,
    "schemas": None,  # None: barcha sxemalar
}


@dataclass(frozen=True)
class ConnParams:
    engine: SourceEngine
    host: str
    port: int | None
    database: str
    username: str
    password: str | None
    options: dict[str, Any] = field(default_factory=dict)

    def opt(self, key: str) -> Any:
        return self.options.get(key, DEFAULT_OPTIONS[key])


class SourceConnectionError(Exception):
    """Ulanish xatosi: reason - mashina o'qiydigan sabab, message - foydalanuvchiga matn."""

    def __init__(self, reason: str, message: str, detail: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.detail = detail


def params_from_source(ds: DataSource, password: str | None = None) -> ConnParams:
    if password is None and ds.secret_encrypted:
        password = json.loads(decrypt(ds.secret_encrypted)).get("password")
    return ConnParams(
        engine=ds.engine,
        host=ds.host or "",
        port=ds.port,
        database=ds.database or "",
        username=ds.username or "",
        password=password,
        options=dict(ds.options or {}),
    )


def _ssl_context(mode: str) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if mode == "require":
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def build_url(p: ConnParams) -> tuple[URL, dict[str, Any]]:
    """SQLAlchemy URL va drayverga beriladigan connect_args."""
    connect_timeout = settings.DATASOURCE_CONNECT_TIMEOUT
    timeout = int(p.opt("timeout_seconds"))
    ssl_mode = p.opt("ssl_mode")
    port = p.port or DEFAULT_PORTS.get(p.engine)

    if p.engine == SourceEngine.POSTGRES:
        url = URL.create("postgresql+psycopg", p.username, p.password, p.host, port, p.database)
        pg_args: dict[str, Any] = {
            "connect_timeout": connect_timeout,
            "sslmode": {"disabled": "disable", "require": "require", "verify": "verify-full"}[ssl_mode],
            "application_name": "smaug",
            "options": f"-c statement_timeout={timeout * 1000} -c default_transaction_read_only=on",
        }
        return url, pg_args

    if p.engine == SourceEngine.MYSQL:
        url = URL.create("mysql+pymysql", p.username, p.password, p.host, port, p.database, {"charset": "utf8mb4"})
        args: dict[str, Any] = {
            "connect_timeout": connect_timeout,
            "read_timeout": timeout,
            "write_timeout": timeout,
            "init_command": "SET SESSION TRANSACTION READ ONLY",
        }
        if ssl_mode != "disabled":
            args["ssl"] = _ssl_context(ssl_mode)
        return url, args

    if p.engine == SourceEngine.MSSQL:
        query = {"driver": MSSQL_DRIVER, "ApplicationIntent": "ReadOnly"}
        if ssl_mode == "disabled":
            query |= {"Encrypt": "no"}
        elif ssl_mode == "require":
            query |= {"Encrypt": "yes", "TrustServerCertificate": "yes"}
        else:
            query |= {"Encrypt": "yes", "TrustServerCertificate": "no"}
        url = URL.create("mssql+pyodbc", p.username, p.password, p.host, port, p.database, query)
        return url, {"timeout": connect_timeout}

    raise ValueError(f"SQL drayveri yo'q: {p.engine}")


def _make_engine(p: ConnParams, *, pooled: bool) -> Engine:
    url, connect_args = build_url(p)
    kwargs: dict[str, Any] = {"connect_args": connect_args, "hide_parameters": True}
    if pooled and not url.drivername.startswith("sqlite"):
        size = int(p.opt("pool_size"))
        kwargs |= {"pool_size": size, "max_overflow": size, "pool_pre_ping": True, "pool_recycle": 1800}
    elif not pooled:
        kwargs["poolclass"] = NullPool
    engine = create_engine(url, **kwargs)

    if p.engine == SourceEngine.MSSQL:
        timeout = int(p.opt("timeout_seconds"))

        @event.listens_for(engine, "connect")
        def _set_query_timeout(dbapi_conn: Any, _: Any) -> None:
            dbapi_conn.timeout = timeout  # pyodbc: so'rov timeout'i (soniya)

    return engine


_engines: dict[uuid.UUID, tuple[datetime, Engine]] = {}
_lock = threading.Lock()


def get_engine(ds: DataSource) -> Engine:
    """Manba uchun pool'li engine. Manba o'zgarsa (updated_at), yangisi yaratiladi."""
    with _lock:
        cached = _engines.get(ds.id)
        if cached and cached[0] == ds.updated_at:
            return cached[1]
        if cached:
            cached[1].dispose()
        engine = _make_engine(params_from_source(ds), pooled=True)
        _engines[ds.id] = (ds.updated_at, engine)
        return engine


def dispose_engine(ds_id: uuid.UUID) -> None:
    with _lock:
        cached = _engines.pop(ds_id, None)
    if cached:
        cached[1].dispose()


# ---------------------------------------------------------------- Xatolarni tasniflash

_ERROR_PATTERNS: list[tuple[str, str, tuple[str, ...]]] = [
    (
        "host_not_allowed",
        "Server bu manzildan ulanishga ruxsat bermaydi (pg_hba.conf)",
        ("pg_hba.conf",),
    ),
    (
        "auth_failed",
        "Foydalanuvchi nomi yoki parol noto'g'ri",
        (
            "password authentication failed",
            "access denied for user",
            "login failed for user",
            "no password supplied",
            'role "',
        ),
    ),
    (
        "database_not_found",
        "Baza topilmadi",
        ("does not exist", "unknown database", "cannot open database"),
    ),
    (
        "host_not_found",
        "Host topilmadi",
        (
            "could not translate host name",
            "name or service not known",
            "nodename nor servname",
            "getaddrinfo",
            "unknown mysql server host",
            "no such host",
            "temporary failure in name resolution",
        ),
    ),
    (
        "ssl_error",
        "SSL xatosi",
        ("ssl", "certificate", "tls"),
    ),
    (
        "port_closed",
        "Serverga ulanib bo'lmadi: port yopiq yoki server ishlamayapti",
        ("connection refused", "can't connect to mysql server", "actively refused", "tcp provider"),
    ),
    (
        "timeout",
        "Ulanish vaqti tugadi: host yoki port javob bermayapti",
        ("timeout", "timed out", "login timeout expired"),
    ),
    (
        "driver_missing",
        "Bu baza uchun drayver o'rnatilmagan",
        ("can't open lib", "data source name not found", "no module named"),
    ),
]


def classify_error(exc: BaseException) -> SourceConnectionError:
    raw = str(getattr(exc, "orig", None) or exc)
    lowered = raw.lower()
    for reason, message, needles in _ERROR_PATTERNS:
        if any(n in lowered for n in needles):
            return SourceConnectionError(reason, message, raw[:500])
    return SourceConnectionError("unknown", "Ulanishda xato", raw[:500])


# ---------------------------------------------------------------- Read-only tekshiruvi

_PG_WRITE_CHECK = text(
    """
    SELECT
      COALESCE((SELECT rolsuper FROM pg_roles WHERE rolname = current_user), false) AS superuser,
      has_database_privilege(current_database(), 'CREATE') AS create_schema,
      EXISTS (
        SELECT 1 FROM pg_namespace n
        WHERE n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
          AND has_schema_privilege(n.oid, 'CREATE')
      ) AS create_table,
      EXISTS (
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p') AND n.nspname NOT LIKE 'pg\\_%' AND n.nspname <> 'information_schema'
          AND has_table_privilege(c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE')
      ) AS write_data
    """
)

_MSSQL_WRITE_CHECK = text(
    """
    SELECT
      IS_SRVROLEMEMBER('sysadmin') AS superuser,
      IS_ROLEMEMBER('db_owner') AS db_owner,
      IS_ROLEMEMBER('db_datawriter') AS write_data,
      IS_ROLEMEMBER('db_ddladmin') AS ddl,
      HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'INSERT') AS can_insert,
      HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'UPDATE') AS can_update,
      HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'DELETE') AS can_delete,
      HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', 'CREATE TABLE') AS create_table
    """
)

_MYSQL_WRITE_PRIVS = re.compile(r"\b(ALL PRIVILEGES|INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|TRUNCATE)\b", re.I)


def write_privileges(conn: Any) -> list[str]:
    """Ulangan foydalanuvchining yozish huquqlari. Bo'sh ro'yxat: read-only."""
    dialect = conn.dialect.name
    if dialect == "postgresql":
        row = conn.execute(_PG_WRITE_CHECK).mappings().one()
        return [k for k, v in row.items() if v]
    if dialect == "mssql":
        row = conn.execute(_MSSQL_WRITE_CHECK).mappings().one()
        return [k for k, v in row.items() if v]
    if dialect == "mysql":
        found: set[str] = set()
        for (grant,) in conn.execute(text("SHOW GRANTS FOR CURRENT_USER()")):
            privileges = grant.split(" ON ", 1)[0]
            found.update(m.upper() for m in _MYSQL_WRITE_PRIVS.findall(privileges))
        return sorted(found)
    return []


def readonly_sql(engine: SourceEngine, database: str) -> str:
    """Mijoz bazasida read-only foydalanuvchi yaratish uchun tayyor SQL."""
    if engine == SourceEngine.POSTGRES:
        db = database.replace('"', '""')
        return (
            "CREATE ROLE smaug_reader LOGIN PASSWORD '<kuchli_parol>';\n"
            f'GRANT CONNECT ON DATABASE "{db}" TO smaug_reader;\n'
            "GRANT USAGE ON SCHEMA public TO smaug_reader;\n"
            "GRANT SELECT ON ALL TABLES IN SCHEMA public TO smaug_reader;\n"
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO smaug_reader;\n"
            "-- Boshqa sxemalar uchun oxirgi uch qatorni sxema nomi bilan takrorlang"
        )
    if engine == SourceEngine.MYSQL:
        db = database.replace("`", "``")
        return (
            "CREATE USER 'smaug_reader'@'%' IDENTIFIED BY '<kuchli_parol>';\n"
            f"GRANT SELECT, SHOW VIEW ON `{db}`.* TO 'smaug_reader'@'%';"
        )
    db = database.replace("]", "]]")
    return (
        "CREATE LOGIN smaug_reader WITH PASSWORD = '<kuchli_parol>';\n"
        f"USE [{db}];\n"
        "CREATE USER smaug_reader FOR LOGIN smaug_reader;\n"
        "ALTER ROLE db_datareader ADD MEMBER smaug_reader;"
    )


@dataclass
class CheckResult:
    server_version: str | None
    write_privileges: list[str]


def check_connection(p: ConnParams) -> CheckResult:
    """Ulanib ko'radi va yozish huquqlarini tekshiradi. Xato bo'lsa SourceConnectionError."""
    try:
        engine = _make_engine(p, pooled=False)
    except Exception as exc:  # noqa: BLE001 - drayver yuklanmasa ham aniq xato qaytariladi
        raise classify_error(exc) from exc
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version = conn.dialect.server_version_info
            try:
                privileges = write_privileges(conn)
            except Exception:  # noqa: BLE001 - tekshiruvga ruxsat bo'lmasa, ulanish baribir yaroqli
                privileges = []
    except Exception as exc:  # noqa: BLE001
        raise classify_error(exc) from exc
    finally:
        engine.dispose()
    return CheckResult(
        server_version=".".join(str(v) for v in version) if version else None,
        write_privileges=privileges,
    )
