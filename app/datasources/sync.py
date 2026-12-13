"""Sxema sinxronizatsiyasi va ustunlarni skanerlash (worker'da ishlaydi).

- sync: sxemalar, jadvallar, view'lar, ustunlar, turlar, PK va FK. Ma'lumot nusxalanmaydi.
  Manbada yo'qolgan jadval va ustunlar is_active=false bo'ladi (bog'langan obyektlar buzilmaydi).
- scan: ustun statistikasi (null %, min, max, noyob qiymatlar soni) va kategoriya ustunlari uchun
  birinchi 1000 ta noyob qiymat (filtr dropdown'lari).
"""

import logging
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Connection, Engine, distinct, func, inspect, literal_column, select, text
from sqlalchemy import column as sa_column
from sqlalchemy import table as sa_table
from sqlalchemy.engine.interfaces import ReflectedColumn
from sqlalchemy.engine.reflection import Inspector, ObjectKind
from sqlalchemy.orm import Session
from sqlalchemy.types import Enum as SaEnum
from sqlalchemy.types import TypeEngine

from app.core.values import to_jsonable
from app.datasources.models import DataSource, DbColumn, DbTable, SemanticType, TableType
from app.db.base import utcnow

log = logging.getLogger(__name__)

CACHED_VALUES_LIMIT = 1000
CATEGORY_MAX_DISTINCT = 255

_SYSTEM_SCHEMAS = {"information_schema", "pg_catalog", "pg_toast", "mysql", "performance_schema", "sys", "guest"}

Progress = Callable[[int], None]


def _is_system_schema(name: str) -> bool:
    lowered = name.lower()
    return lowered in _SYSTEM_SCHEMAS or lowered.startswith(("pg_temp", "pg_toast", "db_"))


def schemas_to_sync(insp: Inspector, ds: DataSource) -> list[str]:
    wanted = (ds.options or {}).get("schemas")
    if wanted:
        return list(wanted)
    if insp.dialect.name == "mysql":
        # MySQL'da sxema = baza: faqat ulangan baza
        return [insp.default_schema_name or ds.database or ""]
    return [s for s in insp.get_schema_names() if not _is_system_schema(s)]


def _type_name(sa_type: TypeEngine, dialect: Any) -> str:
    try:
        return str(sa_type.compile(dialect=dialect))[:255]
    except Exception:  # noqa: BLE001 - noma'lum turlar uchun
        return type(sa_type).__name__[:255]


def semantic_type(sa_type: TypeEngine, name: str, *, is_pk: bool, is_fk: bool) -> SemanticType:
    if is_pk or is_fk:
        return SemanticType.ID
    if isinstance(sa_type, SaEnum):
        return SemanticType.CATEGORY
    try:
        py = sa_type.python_type
    except NotImplementedError:
        py = None
    if isinstance(sa_type, Boolean) or py is bool:
        return SemanticType.BOOLEAN
    if py in (int, float, Decimal):
        lowered = name.lower()
        return SemanticType.ID if lowered == "id" or lowered.endswith("_id") else SemanticType.NUMBER
    if py is datetime:
        return SemanticType.DATETIME
    if py is date:
        return SemanticType.DATE
    if py is str:
        return SemanticType.STRING
    return SemanticType.OTHER


def _row_estimates(conn: Connection, schema: str) -> dict[str, int]:
    """Jadvallardagi taxminiy qatorlar soni (statistikadan, COUNT(*) siz)."""
    dialect = conn.dialect.name
    if dialect == "postgresql":
        sql = text(
            "SELECT c.relname, c.reltuples::bigint FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = :schema AND c.relkind IN ('r', 'p', 'm')"
        )
    elif dialect == "mysql":
        sql = text(
            "SELECT TABLE_NAME, TABLE_ROWS FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = :schema AND TABLE_TYPE = 'BASE TABLE'"
        )
    elif dialect == "mssql":
        sql = text(
            "SELECT t.name, SUM(p.rows) FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id "
            "JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1) "
            "WHERE s.name = :schema GROUP BY t.name"
        )
    else:
        return {}
    try:
        return {name: max(int(rows or 0), 0) for name, rows in conn.execute(sql, {"schema": schema})}
    except Exception:  # noqa: BLE001 - statistikaga ruxsat bo'lmasligi mumkin
        log.warning("Qatorlar sonini olib bo'lmadi: %s", schema)
        return {}


def _reflect_schema(insp: Inspector, schema: str) -> dict[str, dict[str, Any]]:
    """{jadval: {type, columns, pk, fks}}"""
    tables = {name: TableType.TABLE for name in insp.get_table_names(schema=schema)}
    tables |= {name: TableType.VIEW for name in insp.get_view_names(schema=schema)}
    kind = ObjectKind.TABLE | ObjectKind.VIEW
    columns = {key[1]: cols for key, cols in insp.get_multi_columns(schema=schema, kind=kind).items()}
    pks = {key[1]: pk for key, pk in insp.get_multi_pk_constraint(schema=schema, kind=kind).items()}
    fks = {key[1]: fk for key, fk in insp.get_multi_foreign_keys(schema=schema, kind=kind).items()}
    return {
        name: {
            "type": ttype,
            "columns": columns.get(name, []),
            "pk": set(pks[name].get("constrained_columns") or []) if name in pks else set(),
            "fks": fks.get(name) or [],
        }
        for name, ttype in tables.items()
    }


def sync_schema(db: Session, ds: DataSource, engine: Engine, progress: Progress | None = None) -> dict[str, int]:
    """Manba sxemasini metadata bazasiga yozadi. Commit chaqiruvchida."""
    insp = inspect(engine)
    schemas = schemas_to_sync(insp, ds)
    existing = {(t.schema, t.name): t for t in db.query(DbTable).filter(DbTable.data_source_id == ds.id)}
    seen: set[tuple[str, str]] = set()
    fk_links: list[tuple[DbColumn, tuple[str, str, str]]] = []
    columns_by_key: dict[tuple[str, str, str], DbColumn] = {}
    stats = {"schemas": len(schemas), "tables": 0, "columns": 0}

    with engine.connect() as conn:
        for index, schema in enumerate(schemas):
            reflected = _reflect_schema(insp, schema)
            estimates = _row_estimates(conn, schema)
            for name, info in reflected.items():
                table = existing.get((schema, name))
                if table is None:
                    table = DbTable(data_source_id=ds.id, schema=schema, name=name, type=info["type"])
                    db.add(table)
                    existing[(schema, name)] = table
                table.type = info["type"]
                table.is_active = True
                table.row_estimate = estimates.get(name) if info["type"] == TableType.TABLE else None
                seen.add((schema, name))
                stats["tables"] += 1

                fk_targets: dict[str, tuple[str, str, str]] = {}
                for fk in info["fks"]:
                    ref_schema = fk.get("referred_schema") or schema
                    for src, dst in zip(fk["constrained_columns"], fk["referred_columns"], strict=False):
                        fk_targets[src] = (ref_schema, fk["referred_table"], dst)

                _sync_columns(table, info["columns"], info["pk"], fk_targets, engine, fk_links, columns_by_key)
                stats["columns"] += len(info["columns"])
            if progress:
                progress(int((index + 1) / max(len(schemas), 1) * 90))

    for key, table in existing.items():
        if key not in seen:
            table.is_active = False

    db.flush()
    for col, target in fk_links:
        ref = columns_by_key.get(target)
        col.fk_column_id = ref.id if ref is not None else None
    return stats


def _sync_columns(
    table: DbTable,
    reflected: list[ReflectedColumn],
    pk: set[str],
    fk_targets: dict[str, tuple[str, str, str]],
    engine: Engine,
    fk_links: list[tuple[DbColumn, tuple[str, str, str]]],
    columns_by_key: dict[tuple[str, str, str], DbColumn],
) -> None:
    by_name = {c.name: c for c in table.columns}
    names = set()
    for position, info in enumerate(reflected):
        name = info["name"]
        names.add(name)
        col = by_name.get(name)
        sem = semantic_type(info["type"], name, is_pk=name in pk, is_fk=name in fk_targets)
        if col is None:
            col = DbColumn(name=name, position=position, db_type="", semantic_type=sem, stats={})
            table.columns.append(col)
        # Skaner aniqlagan kategoriya sinxronda yo'qolmaydi
        elif not (col.semantic_type == SemanticType.CATEGORY and sem == SemanticType.STRING):
            col.semantic_type = sem
        col.db_type = _type_name(info["type"], engine.dialect)
        col.position = position
        col.is_pk = name in pk
        col.is_active = True
        columns_by_key[(table.schema, table.name, name)] = col
        if name in fk_targets:
            fk_links.append((col, fk_targets[name]))
        else:
            col.fk_column_id = None
    for col in table.columns:
        if col.name not in names:
            col.is_active = False


# ---------------------------------------------------------------- Skanerlash

_STAT_MINMAX = {SemanticType.NUMBER, SemanticType.DATE, SemanticType.DATETIME}
_STAT_DISTINCT = {
    SemanticType.NUMBER,
    SemanticType.DATE,
    SemanticType.DATETIME,
    SemanticType.STRING,
    SemanticType.CATEGORY,
    SemanticType.BOOLEAN,
    SemanticType.ID,
}
_CACHE_VALUES = {SemanticType.STRING, SemanticType.CATEGORY, SemanticType.BOOLEAN}


def _scan_table(conn: Connection, table: DbTable) -> None:
    cols = [c for c in table.columns if c.is_active and c.semantic_type != SemanticType.OTHER]
    if not cols:
        return
    t = sa_table(table.name, *[sa_column(c.name) for c in cols], schema=table.schema)

    exprs: list[Any] = [func.count().label("_total")]
    plan: list[tuple[DbColumn, str]] = []
    for i, col in enumerate(cols):
        c = t.c[col.name]
        exprs.append(func.count(c).label(f"n{i}"))
        plan.append((col, "nonnull"))
        if col.semantic_type in _STAT_MINMAX:
            exprs += [func.min(c).label(f"min{i}"), func.max(c).label(f"max{i}")]
        if col.semantic_type in _STAT_DISTINCT:
            exprs.append(func.count(distinct(c)).label(f"d{i}"))

    row = conn.execute(select(*exprs).select_from(t)).mappings().one()
    total = int(row["_total"] or 0)
    for i, col in enumerate(cols):
        nonnull = int(row[f"n{i}"] or 0)
        stats: dict[str, Any] = {
            "row_count": total,
            "null_count": total - nonnull,
            "null_percent": round((total - nonnull) / total * 100, 2) if total else 0.0,
        }
        if f"min{i}" in row:
            stats["min"] = to_jsonable(row[f"min{i}"])
            stats["max"] = to_jsonable(row[f"max{i}"])
        distinct_count = row.get(f"d{i}")
        if distinct_count is not None:
            stats["distinct_count"] = int(distinct_count)
        col.stats = stats

        if col.semantic_type in _CACHE_VALUES and distinct_count is not None:
            if int(distinct_count) <= CACHED_VALUES_LIMIT:
                c = t.c[col.name]
                values = conn.execute(
                    select(c).select_from(t).where(c.is_not(None)).group_by(c).order_by(c).limit(CACHED_VALUES_LIMIT)
                ).scalars()
                col.cached_values = [to_jsonable(v) for v in values]
            else:
                col.cached_values = None
            if col.semantic_type == SemanticType.STRING and 0 < int(distinct_count) <= CATEGORY_MAX_DISTINCT:
                col.semantic_type = SemanticType.CATEGORY
            elif col.semantic_type == SemanticType.CATEGORY and int(distinct_count) > CATEGORY_MAX_DISTINCT:
                col.semantic_type = SemanticType.STRING
    table.row_estimate = total


def scan_source(db: Session, ds: DataSource, engine: Engine, progress: Progress | None = None) -> dict[str, Any]:
    """Faol jadvallarni skanerlaydi. Bitta jadvaldagi xato (timeout) qolganlarini to'xtatmaydi."""
    tables = (
        db.query(DbTable)
        .filter(DbTable.data_source_id == ds.id, DbTable.is_active.is_(True))
        .order_by(DbTable.schema, DbTable.name)
        .all()
    )
    failed: list[str] = []
    for index, table in enumerate(tables):
        try:
            with engine.connect() as conn:
                _scan_table(conn, table)
        except Exception as exc:  # noqa: BLE001
            log.warning("Jadvalni skanerlab bo'lmadi: %s.%s: %s", table.schema, table.name, type(exc).__name__)
            failed.append(f"{table.schema}.{table.name}")
        if progress:
            progress(int((index + 1) / max(len(tables), 1) * 95))
    ds.last_scanned_at = utcnow()
    return {"tables": len(tables), "failed": failed}


def preview_rows(engine: Engine, table: DbTable, limit: int = 100) -> tuple[list[str], list[list[Any]]]:
    cols = [c.name for c in table.columns if c.is_active]
    t = sa_table(table.name, *[sa_column(c) for c in cols], schema=table.schema)
    query = select(*[t.c[c] for c in cols]) if cols else select(literal_column("*")).select_from(t)
    with engine.connect() as conn:
        result = conn.execute(query.select_from(t).limit(limit))
        names = list(result.keys())
        rows = [[to_jsonable(v) for v in row] for row in result]
    return names, rows
