"""So'rovni tayyorlash (tekshirish / kompilyatsiya), keshlash, bajarish va logga yozish.

Ruxsat bu yerda emas, router'larda tekshiriladi. Faqat builder manbasi saqlangan savol bo'lsa, o'sha savolni
ko'rish ruxsati (check_view) shu yerda tekshiriladi.
"""

import hashlib
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.dialects import mssql, mysql, postgresql, sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql import FromClause, Select

from app.core.config import settings
from app.core.errors import AppError, ErrorCode, conflict, not_found
from app.datasources import drivers
from app.datasources.models import DataSource, DbTable, SemanticType
from app.datasources.service import get_table
from app.files import storage
from app.files.models import FileStatus, UploadedFile
from app.query import executor, rls, template
from app.query.compiler import OutputColumn, compile_spec, invalid, suggest_viz
from app.query.models import ExecutionStatus, QueryExecution, QueryMode
from app.query.schemas import ResultColumn, RunOut
from app.query.spec import QuerySpec
from app.query.store import store
from app.query.validator import not_allowed, validate_sql
from app.questions.models import Question
from app.questions.service import can_view
from app.users.models import User

log = logging.getLogger(__name__)

DEFAULT_MAX_ROWS = 10_000
HARD_MAX_ROWS = 100_000
MAX_TIMEOUT = 300
_MAX_DEPTH = 3
_CACHE_MAX_BYTES = 5 * 1024 * 1024
# Ko'rsatish uchun SQL: "named" paramstyle bilan % belgisi ikkilanmaydi
_DISPLAY_DIALECTS: dict[str, Any] = {
    "postgresql": postgresql.dialect,
    "duckdb": postgresql.dialect,
    "mysql": mysql.dialect,
    "mssql": mssql.dialect,
    "sqlite": sqlite.dialect,
}


@dataclass
class Prepared:
    mode: QueryMode
    source: DataSource
    sql: str  # bajariladigan so'rov matni (ko'rsatish, log va kesh kaliti uchun)
    statement: str | Select | sa.TextClause | None = None  # SQL manbasi uchun
    duck_sql: str = ""  # fayllar manbasi uchun
    params: list[Any] = field(default_factory=list)
    files: dict[str, Path] = field(default_factory=dict)
    versions: list[str] = field(default_factory=list)  # fayllar yangilansa kesh eskiradi
    spec: QuerySpec | None = None
    columns: list[OutputColumn] | None = None  # faqat builder


def max_rows(ds: DataSource) -> int:
    return min(int((ds.options or {}).get("max_rows") or DEFAULT_MAX_ROWS), HARD_MAX_ROWS)


def _timeout(ds: DataSource) -> int:
    return min(
        int((ds.options or {}).get("timeout_seconds") or drivers.DEFAULT_OPTIONS["timeout_seconds"]), MAX_TIMEOUT
    )


def _today() -> date:
    return datetime.now(ZoneInfo(settings.TIMEZONE)).date()


# ---------------------------------------------------------------- Fayllar


def _file_tables(db: Session, ds: DataSource) -> dict[str, tuple[DbTable, UploadedFile]]:
    rows = db.execute(
        select(DbTable, UploadedFile)
        .join(UploadedFile, UploadedFile.table_id == DbTable.id)
        .where(DbTable.data_source_id == ds.id, DbTable.is_active.is_(True), UploadedFile.status == FileStatus.READY)
    )
    return {table.name.lower(): (table, uf) for table, uf in rows}


def _attach_files(db: Session, prepared: Prepared, refs: set[str]) -> None:
    available = _file_tables(db, prepared.source)
    for name in sorted(refs):
        found = available.get(name)
        if found is None:
            raise not_allowed(f"'{name}' jadvali topilmadi", available=sorted(available))
        table, uf = found
        prepared.files[table.name] = storage.duckdb_path(uf.id)
        prepared.versions.append(f"{uf.id}:{uf.updated_at.isoformat()}")


def _file_refs(refs: list[tuple[str, str]]) -> set[str]:
    for schema, name in refs:
        if schema.lower() not in ("", "files"):
            raise not_allowed(f"'{schema}.{name}' jadvaliga murojaat qilib bo'lmaydi")
    return {name.lower() for _, name in refs}


# ---------------------------------------------------------------- SQL muharriri


def _duck_compile(clause: sa.TextClause) -> tuple[str, list[Any]]:
    compiled = clause.compile(
        dialect=postgresql.dialect(paramstyle="numeric_dollar"), compile_kwargs={"render_postcompile": True}
    )
    return str(compiled), [compiled.params[name] for name in compiled.positiontup or []]


def prepare_sql(db: Session, ds: DataSource, sql: str, values: dict[str, Any] | None = None) -> Prepared:
    """values: {{teg}} qiymatlari (dashboard filtrlari yoki muharrirdagi sinov qiymatlari)."""
    limit = max_rows(ds) + 1
    if template.has_template(sql):
        tagged = template.render(sql, ds.engine, values)
        validated = tagged.query
        clause = tagged.text(limit=limit)
        prepared = Prepared(mode=QueryMode.SQL, source=ds, sql=tagged.display(limit=limit), statement=clause)
        if ds.is_files:
            prepared.duck_sql, prepared.params = _duck_compile(clause)
    else:
        validated = validate_sql(sql, ds.engine)
        rendered = validated.render(limit=limit)
        prepared = Prepared(mode=QueryMode.SQL, source=ds, sql=rendered, statement=rendered, duck_sql=rendered)
    if ds.is_files:
        _attach_files(db, prepared, _file_refs(validated.table_refs()))
    return prepared


# ---------------------------------------------------------------- Query builder


def _flavor(ds: DataSource) -> str:
    if ds.is_files:
        return "duckdb"
    try:
        return drivers.get_engine(ds).dialect.name
    except Exception as exc:  # noqa: BLE001 - drayver o'rnatilmagan bo'lishi mumkin
        error = drivers.classify_error(exc)
        raise AppError(ErrorCode.CONNECTION_FAILED, error.message, details={"reason": error.reason}) from exc


def _table_source(
    db: Session, user: User, ds: DataSource, table_id: uuid.UUID, refs: set[str]
) -> tuple[FromClause, dict[str, SemanticType]]:
    table, owner = get_table(db, ds.org_id, table_id)
    if owner.id != ds.id or not table.is_active:
        raise not_found("Jadval")
    columns = {c.name: c.semantic_type for c in sorted(table.columns, key=lambda c: c.position) if c.is_active}
    if ds.is_files:
        refs.add(table.name.lower())
    source: FromClause = sa.table(table.name, *[sa.column(n) for n in columns], schema=table.schema)
    # RLS eng oxirgi qatlam: jadvalning o'zi foydalanuvchiga ruxsat etilgan qatorlar bilan almashtiriladi
    clauses = rls.table_clauses(db, user, table, source)
    if clauses:
        source = sa.select(source).where(*clauses).subquery(table.name)
    return source, columns


def _question_source(
    db: Session,
    user: User,
    ds: DataSource,
    question_id: uuid.UUID,
    refs: set[str],
    *,
    check_view: bool,
    seen: tuple[uuid.UUID, ...],
    values: dict[str, Any] | None = None,
) -> tuple[FromClause, dict[str, SemanticType]]:
    question = db.get(Question, question_id)
    if question is None or question.org_id != ds.org_id or (check_view and not can_view(db, user, question)):
        raise not_found("Savol")
    if question.data_source_id != ds.id:
        raise invalid("Manba savol boshqa ma'lumot manbasiga tegishli")
    if question_id in seen or len(seen) >= _MAX_DEPTH:
        raise invalid("Savollar zanjiri juda chuqur yoki o'ziga qaytadi")

    if question.mode == QueryMode.BUILDER:
        spec = QuerySpec.model_validate(question.query_spec)
        if spec.limit is None:  # ichki so'rovda limitsiz ORDER BY ma'nosiz (MSSQL'da xato)
            spec = spec.model_copy(update={"order_by": []})
        query, output = _compile(
            db, user, ds, spec, refs, limit=spec.limit, check_view=False, seen=(*seen, question_id)
        )
        return query.subquery("q"), {c.name: c.type for c in output}

    if not question.result_columns:
        raise invalid("Manba savol hali bajarilmagan: avval uning natijasini bir marta oching")
    columns = {c["name"]: SemanticType(c["type"]) for c in question.result_columns}
    sql = question.sql_text or ""
    if template.has_template(sql):
        tagged = template.render(sql, ds.engine, values)
        validated = tagged.query
        inner = tagged.subquery_text()
    else:
        validated = validate_sql(sql, ds.engine)
        # "\:" - matndagi ikki nuqta parametr deb o'qilmasin
        inner = sa.text("\n" + validated.render_subquery().replace(":", r"\:") + "\n")
    if ds.is_files:
        refs |= _file_refs(validated.table_refs())
    return inner.columns(*[sa.column(n) for n in columns]).subquery("q"), columns


def _compile(
    db: Session,
    user: User,
    ds: DataSource,
    spec: QuerySpec,
    refs: set[str],
    *,
    limit: int | None,
    check_view: bool,
    seen: tuple[uuid.UUID, ...] = (),
    values: dict[str, Any] | None = None,
) -> tuple[Select, list[OutputColumn]]:
    if spec.source.table_id:
        source, columns = _table_source(db, user, ds, spec.source.table_id, refs)
    else:
        assert spec.source.question_id is not None
        source, columns = _question_source(
            db, user, ds, spec.source.question_id, refs, check_view=check_view, seen=seen, values=values
        )
    return compile_spec(spec, source, columns, flavor=_flavor(ds), limit=limit, today=_today())


def prepare_builder(
    db: Session,
    user: User,
    ds: DataSource,
    spec: QuerySpec,
    *,
    check_view: bool = True,
    values: dict[str, Any] | None = None,
) -> Prepared:
    """values: manba SQL savolning {{teg}} qiymatlari (faqat birinchi daraja)."""
    cap = max_rows(ds)
    limit = spec.limit if spec.limit and spec.limit <= cap else cap + 1
    refs: set[str] = set()
    query, output = _compile(db, user, ds, spec, refs, limit=limit, check_view=check_view, values=values)
    flavor = _flavor(ds)
    display = str(
        query.compile(dialect=_DISPLAY_DIALECTS[flavor](paramstyle="named"), compile_kwargs={"literal_binds": True})
    )
    prepared = Prepared(mode=QueryMode.BUILDER, source=ds, sql=display, statement=query, spec=spec, columns=output)
    if ds.is_files:
        compiled = query.compile(
            dialect=postgresql.dialect(paramstyle="numeric_dollar"), compile_kwargs={"render_postcompile": True}
        )
        prepared.duck_sql = str(compiled)
        prepared.params = [compiled.params[name] for name in compiled.positiontup or []]
        _attach_files(db, prepared, refs)
    return prepared


# ---------------------------------------------------------------- Bajarish


def _cache_key(prepared: Prepared) -> str:
    ds = prepared.source
    raw = json.dumps([str(ds.id), ds.updated_at.isoformat(), prepared.sql, max_rows(ds), prepared.versions])
    return "query:result:" + hashlib.sha256(raw.encode()).hexdigest()


def _execute(prepared: Prepared, execution_id: uuid.UUID) -> executor.Rows:
    ds = prepared.source
    if ds.is_files:
        return executor.run_on_files(
            prepared.duck_sql,
            prepared.params,
            prepared.files,
            execution_id=execution_id,
            timeout=_timeout(ds),
            max_rows=max_rows(ds),
        )
    assert prepared.statement is not None
    try:
        engine = drivers.get_engine(ds)
    except Exception as exc:  # noqa: BLE001
        error = drivers.classify_error(exc)
        raise executor.QueryExecutionError("failed", error.message, error.detail) from exc
    return executor.run_on_engine(
        engine, prepared.statement, execution_id=execution_id, timeout=_timeout(ds), max_rows=max_rows(ds)
    )


def fetch(prepared: Prepared, *, ttl: int) -> executor.Rows:
    """Ichki yordamchi so'rov (masalan, filtr qiymatlari): kesh bilan, tarixga yozilmaydi."""
    key = _cache_key(prepared)
    hit = store.get(key) if ttl > 0 else None
    if hit is not None:
        return executor.Rows(**json.loads(hit))
    try:
        rows = _execute(prepared, uuid.uuid4())
    except executor.QueryExecutionError as exc:
        code = ErrorCode.QUERY_TIMEOUT if exc.reason == "timeout" else ErrorCode.QUERY_FAILED
        raise AppError(code, exc.message, details={"reason": exc.reason}) from exc
    if ttl > 0:
        payload = json.dumps(asdict(rows)).encode()
        if len(payload) <= _CACHE_MAX_BYTES:
            store.set(key, payload, ttl)
    return rows


def _result(
    prepared: Prepared,
    rows: executor.Rows,
    *,
    execution_id: uuid.UUID,
    duration_ms: int,
    cached: bool,
    show_sql: bool,
) -> RunOut:
    if prepared.columns is not None:
        columns = [ResultColumn(name=c.name, type=c.type) for c in prepared.columns]
    else:
        columns = [ResultColumn(name=n, type=SemanticType(t)) for n, t in zip(rows.columns, rows.types, strict=True)]
    return RunOut(
        execution_id=execution_id,
        columns=columns,
        rows=rows.rows,
        row_count=len(rows.rows),
        truncated=rows.truncated,
        duration_ms=duration_ms,
        cached=cached,
        sql=prepared.sql if show_sql else None,
        suggested_viz=_suggest(prepared, columns, len(rows.rows)),
    )


def _suggest(prepared: Prepared, columns: list[ResultColumn], row_count: int) -> str:
    if prepared.spec is not None and prepared.columns is not None:
        return suggest_viz(prepared.spec, prepared.columns, row_count)
    types = [c.type for c in columns]
    if row_count == 1 and types == [SemanticType.NUMBER]:
        return "kpi"
    if len(types) >= 2 and all(t == SemanticType.NUMBER for t in types[1:]):
        if types[0] in (SemanticType.DATE, SemanticType.DATETIME):
            return "line"
        if types[0] in (SemanticType.STRING, SemanticType.CATEGORY) and len(types) == 2:
            return "bar"
    return "table"


def run(
    db: Session,
    user: User,
    prepared: Prepared,
    *,
    execution_id: uuid.UUID | None = None,
    question_id: uuid.UUID | None = None,
    use_cache: bool = True,
    cache_ttl: int | None = None,
    show_sql: bool = True,
) -> RunOut:
    """show_sql=False: foydalanuvchida manba ruxsati yo'q (kolleksiya orqali ko'ryapti), SQL va baza
    xatosi matni unga ko'rsatilmaydi va tarixiga yozilmaydi."""
    execution_id = execution_id or uuid.uuid4()
    if db.get(QueryExecution, execution_id) is not None:
        raise conflict("Bu execution_id allaqachon ishlatilgan")
    ttl = settings.QUERY_CACHE_TTL if cache_ttl is None else cache_ttl
    key = _cache_key(prepared)
    record = QueryExecution(
        id=execution_id,
        org_id=user.org_id,
        user_id=user.id,
        data_source_id=prepared.source.id,
        question_id=question_id,
        mode=prepared.mode,
        sql_text=prepared.sql if show_sql else None,
        query_spec=prepared.spec.model_dump(mode="json") if show_sql and prepared.spec else None,
        sql_hash=hashlib.sha256(prepared.sql.encode()).hexdigest(),
    )

    hit = store.get(key) if use_cache and ttl > 0 else None
    if hit is not None:
        rows = executor.Rows(**json.loads(hit))
        record.status, record.duration_ms, record.row_count = ExecutionStatus.SUCCESS, 0, len(rows.rows)
        db.add(record)
        db.commit()
        return _result(prepared, rows, execution_id=execution_id, duration_ms=0, cached=True, show_sql=show_sql)

    db.add(record)
    try:
        db.commit()  # to'xtatish so'rovi yozuvni topishi uchun bajarishdan oldin
    except IntegrityError as exc:  # bir xil execution_id bilan bir vaqtda kelgan ikki so'rov
        db.rollback()
        raise conflict("Bu execution_id allaqachon ishlatilgan") from exc
    started = time.perf_counter()

    def finish(status: ExecutionStatus, *, row_count: int | None = None, error: str | None = None) -> int:
        duration = int((time.perf_counter() - started) * 1000)
        record.status, record.duration_ms, record.row_count, record.error = status, duration, row_count, error
        db.commit()
        return duration

    try:
        rows = _execute(prepared, execution_id)
    except executor.QueryExecutionError as exc:
        status = {"timeout": ExecutionStatus.TIMEOUT, "cancelled": ExecutionStatus.CANCELLED}.get(
            exc.reason, ExecutionStatus.FAILED
        )
        finish(status, error=(exc.detail if show_sql and exc.detail else exc.message)[:500])
        code = ErrorCode.QUERY_TIMEOUT if exc.reason == "timeout" else ErrorCode.QUERY_FAILED
        details: dict[str, Any] = {"reason": exc.reason, "execution_id": str(execution_id)}
        if show_sql and exc.detail:
            details["detail"] = exc.detail
        raise AppError(code, exc.message, details=details) from exc
    except Exception:
        finish(ExecutionStatus.FAILED, error="Ichki xatolik")
        raise

    duration = finish(ExecutionStatus.SUCCESS, row_count=len(rows.rows))
    if ttl > 0:
        payload = json.dumps(asdict(rows)).encode()
        if len(payload) <= _CACHE_MAX_BYTES:
            store.set(key, payload, ttl)
    return _result(prepared, rows, execution_id=execution_id, duration_ms=duration, cached=False, show_sql=show_sql)
