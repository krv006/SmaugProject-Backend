"""Foydalanuvchi SQL'ini tekshirish (TZ: faqat SELECT, bitta buyruq) va qatorlar limitini qo'shish.

Bazaga foydalanuvchining xom matni emas, tekshirilgan daraxtdan qayta yig'ilgan SQL yuboriladi: izohlar
tashlanadi va "parser boshqacha o'qidi" turidagi aylanib o'tishlar (MySQL'da `--1`, `/*! */`) ishlamaydi.

Bu asosiy himoya emas: mijoz bazasida read-only foydalanuvchi bo'lishi shart.
"""

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.core.errors import AppError, ErrorCode
from app.datasources.models import SourceEngine

DIALECTS = {
    SourceEngine.POSTGRES: "postgres",
    SourceEngine.MYSQL: "mysql",
    SourceEngine.MSSQL: "tsql",
    SourceEngine.FILES: "duckdb",
}
MAX_SQL_LENGTH = 100_000

_FORBIDDEN_NODES = tuple(
    getattr(exp, name)
    for name in (
        "Insert",
        "Update",
        "Delete",
        "Merge",
        "Create",
        "Drop",
        "Alter",
        "TruncateTable",
        "Command",
        "Into",
        "Lock",
        "Set",
        "Pragma",
        "Use",
        "Grant",
        "Revoke",
        "Transaction",
        "Commit",
        "Rollback",
        "Copy",
        "Attach",
        "Detach",
        "LoadData",
        "Kill",
    )
    if hasattr(exp, name)
)

# Fayl o'qiydigan, boshqa serverga ulanadigan, sessiyani o'zgartiradigan yoki matn ko'rinishidagi SQL'ni
# bajaradigan funksiyalar (oxirgisi bu tekshiruvni aylanib o'tadi)
_DENIED_NAMES = {
    "set_config",
    "ts_stat",
    "ts_rewrite",
    "connectby",
    "http",
    "http_get",
    "http_post",
    "http_put",
    "http_patch",
    "http_delete",
    "http_head",
    "nextval",
    "setval",
    "load_file",
    "sleep",
    "benchmark",
    "get_lock",
    "release_lock",
    "release_all_locks",
    "sys_exec",
    "sys_eval",
    "openrowset",
    "opendatasource",
    "openquery",
    "openxml",
}
_DENIED_PREFIXES = (
    "pg_",
    "dblink",
    "lo_",
    "xp_",
    "sp_",
    "fn_xe",
    "fn_trace",
    "fn_get_audit",
    "fn_dblog",
    "fn_dump",
    "crosstab",
)
_ALLOWED_DESPITE_PREFIX = {"pg_typeof", "pg_size_pretty"}
_DUCKDB_DENIED_NAMES = {"getenv", "query", "query_table", "glob", "which_secret"}
_DUCKDB_DENIED_PREFIXES = ("read_", "duckdb_", "pragma_", "parquet_", "sniff_", "iceberg_", "delta_", "json_execute")


@dataclass
class ValidatedQuery:
    statement: exp.Expr
    dialect: str

    def render(self, limit: int | None = None) -> str:
        """limit: so'rovda LIMIT bo'lmasa qo'shiladigan qator chegarasi."""
        statement = self.statement
        if limit is not None and isinstance(statement, exp.Query) and not statement.args.get("limit"):
            statement = statement.limit(limit)
        return statement.sql(dialect=self.dialect, comments=False)

    def render_subquery(self) -> str:
        """Boshqa so'rov ichiga qo'yish uchun: limitsiz ORDER BY natijaga ta'sir qilmaydi, MSSQL'da esa xato."""
        statement = self.statement.copy()
        if not statement.args.get("limit") and not statement.args.get("offset"):
            statement.set("order", None)
        return statement.sql(dialect=self.dialect, comments=False)

    def table_refs(self) -> list[tuple[str, str]]:
        """CTE bo'lmagan jadval murojaatlari: (sxema, nom)."""
        ctes = {cte.alias_or_name.lower() for cte in self.statement.find_all(exp.CTE)}
        refs = []
        for table in self.statement.find_all(exp.Table):
            if not isinstance(table.this, exp.Identifier):
                continue  # jadval funksiyasi: nomi funksiyalar tekshiruvidan o'tadi
            if not table.db and table.name.lower() in ctes:
                continue
            refs.append((".".join(p for p in (table.catalog, table.db) if p), table.name))
        return refs


def not_allowed(message: str, **details: object) -> AppError:
    return AppError(ErrorCode.QUERY_NOT_ALLOWED, message, 400, details=dict(details))


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return node.name.lower()
    return node.sql_name().lower()


def _is_denied(name: str, dialect: str) -> bool:
    if name in _ALLOWED_DESPITE_PREFIX:
        return False
    # "_to_xml": query_to_xml, table_to_xmlschema va shu oiladagi boshqalar
    if name in _DENIED_NAMES or name.startswith(_DENIED_PREFIXES) or "_to_xml" in name:
        return True
    if dialect != "duckdb":
        return False
    return name in _DUCKDB_DENIED_NAMES or name.startswith(_DUCKDB_DENIED_PREFIXES) or name.endswith("_scan")


def validate_sql(sql: str, engine: SourceEngine) -> ValidatedQuery:
    """SELECT yoki WITH ... SELECT bo'lgan bitta buyruqni qabul qiladi, aks holda QUERY_NOT_ALLOWED."""
    dialect = DIALECTS[engine]
    if not sql.strip():
        raise not_allowed("SQL bo'sh")
    if len(sql) > MAX_SQL_LENGTH:
        raise not_allowed("SQL juda uzun")
    try:
        parsed = sqlglot.parse(sql, read=dialect)
    except (SqlglotError, RecursionError) as exc:
        raise not_allowed("SQL tahlil qilinmadi", detail=str(exc)[:300]) from exc
    statements = [s for s in parsed if s is not None and not isinstance(s, exp.Semicolon)]
    if len(statements) != 1:
        raise not_allowed("Faqat bitta buyruq yuborish mumkin")

    statement = statements[0]
    root = statement
    while isinstance(root, exp.Subquery):
        root = root.this
    if not isinstance(root, exp.Select | exp.SetOperation):
        raise not_allowed("Faqat SELECT va WITH ... SELECT so'rovlari ruxsat etiladi")

    for node in statement.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise not_allowed("So'rovda taqiqlangan amal bor", node=type(node).__name__)
        if isinstance(node, exp.Table) and isinstance(node.this, exp.Dot):
            raise not_allowed("Boshqa serverdagi jadvalga murojaat taqiqlangan")
        if isinstance(node, exp.Func):
            name = _function_name(node)
            if _is_denied(name, dialect):
                raise not_allowed(f"'{name}' funksiyasi taqiqlangan", function=name)
    return ValidatedQuery(statement=statement, dialect=dialect)
