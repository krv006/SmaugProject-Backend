"""Faylni DuckDB jadvaliga import qilish (faqat worker'da: DuckDB'ga bitta jarayon yozadi).

Oqim: fayl qatorlari o'qiladi -> turlarga o'giriladi -> vaqtinchalik toza CSV -> DuckDB read_csv.
Yangi DuckDB fayli yonida yaratiladi va tayyor bo'lgach eski faylni atomik almashtiradi,
shuning uchun API import paytida ham eski jadvalni o'qiyveradi.
"""

import csv
import os
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy.orm import Session

from app.core.values import to_jsonable
from app.datasources.models import DataSource, DbColumn, DbTable, SemanticType, TableType
from app.datasources.sync import CACHED_VALUES_LIMIT, CATEGORY_MAX_DISTINCT
from app.files import storage
from app.files.models import FileStatus, UploadedFile
from app.files.parse import ColumnType, FileParseError, ReadOptions, SheetReader, convert, inspect_file

Progress = Callable[[int], None]

_INT64_MAX = 2**63 - 1
_DUCK_TYPES = {
    ColumnType.TEXT: "VARCHAR",
    ColumnType.DATE: "DATE",
    ColumnType.DATETIME: "TIMESTAMP",
    ColumnType.BOOLEAN: "BOOLEAN",
}
_SEMANTIC = {
    ColumnType.NUMBER: SemanticType.NUMBER,
    ColumnType.TEXT: SemanticType.STRING,
    ColumnType.DATE: SemanticType.DATE,
    ColumnType.DATETIME: SemanticType.DATETIME,
    ColumnType.BOOLEAN: SemanticType.BOOLEAN,
}


@dataclass
class ColumnSpec:
    index: int
    name: str
    type: ColumnType
    date_format: str | None = None
    skip: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ColumnSpec":
        return cls(
            index=int(data["index"]),
            name=str(data["name"]),
            type=ColumnType(data["type"]),
            date_format=data.get("date_format"),
            skip=bool(data.get("skip", False)),
        )


@dataclass
class ConvertStats:
    rows: int = 0
    failed: dict[str, int] = field(default_factory=dict)
    integral: dict[str, bool] = field(default_factory=dict)
    truncated_rows: int = 0


class ColumnsMismatchError(FileParseError):
    def __init__(self, missing: list[str], extra: list[str]) -> None:
        super().__init__("Fayl ustunlari jadval ustunlariga mos kelmaydi")
        self.missing = missing
        self.extra = extra


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def read_options(options: dict[str, Any]) -> ReadOptions:
    return ReadOptions(
        sheet=options.get("sheet"),
        header_row=int(options.get("header_row", 1)),
        skip_rows=int(options.get("skip_rows", 0)),
        delimiter=options.get("delimiter"),
        encoding=options.get("encoding"),
    )


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return value


def write_clean_csv(
    path: Path, uf: UploadedFile, options: ReadOptions, specs: list[ColumnSpec], out: Path, progress: Progress | None
) -> ConvertStats:
    active = [s for s in specs if not s.skip]
    stats = ConvertStats(failed={s.name: 0 for s in active}, integral={s.name: True for s in active})
    width = max((s.index for s in specs), default=-1) + 1
    reader = SheetReader(path, uf.file_type, options)
    size = max(uf.size_bytes, 1)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([s.name for s in active])
        for row in reader.rows():
            if len(row) > width and any(v not in (None, "") for v in row[width:]):
                stats.truncated_rows += 1
            values = []
            for spec in active:
                raw = row[spec.index] if spec.index < len(row) else None
                value, failed = convert(raw, spec.type, spec.date_format)
                if failed:
                    stats.failed[spec.name] += 1
                if spec.type == ColumnType.NUMBER and value is not None:
                    if not (isinstance(value, int) or float(value).is_integer()) or abs(value) > _INT64_MAX:
                        stats.integral[spec.name] = False
                    elif isinstance(value, float):
                        value = int(value)
                values.append(_csv_value(value))
            writer.writerow(values)
            stats.rows += 1
            if progress and stats.rows % 50_000 == 0:
                # Taxminiy: faqat CSV'da hajmga qarab, Excel'da bosqichma-bosqich
                progress(min(80, 10 + int(f.tell() / size * 70)))
    return stats


def _duck_type(spec: ColumnSpec, stats: ConvertStats) -> str:
    if spec.type == ColumnType.NUMBER:
        return "BIGINT" if stats.integral.get(spec.name, False) else "DOUBLE"
    return _DUCK_TYPES[spec.type]


def _read_csv_sql(csv_path: Path, columns: dict[str, str]) -> str:
    struct = "{" + ", ".join(f"{_lit(n)}: {_lit(t)}" for n, t in columns.items()) + "}"
    return (
        f"read_csv({_lit(str(csv_path))}, header=true, auto_detect=false, delim=',', quote='\"', "
        f"escape='\"', columns={struct})"
    )


def specs_for_update(path: Path, uf: UploadedFile, options: ReadOptions) -> list[ColumnSpec]:
    """Replace/append: yangi faylning ustunlari nom bo'yicha avvalgi sozlamalarga moslanadi."""
    previous = {s["name"]: ColumnSpec.from_dict(s) for s in uf.import_options.get("columns", [])}
    info = inspect_file(path, uf.file_type, options)
    specs = []
    for col in info.columns:
        old = previous.get(col.name)
        if old:
            specs.append(ColumnSpec(col.index, col.name, old.type, old.date_format, old.skip))
        else:
            specs.append(ColumnSpec(col.index, col.name, col.type, col.date_format))
    return specs


def run_import(
    db: Session,
    uf: UploadedFile,
    files_source: DataSource,
    *,
    mode: str,
    source_path: Path,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """mode: import / replace / append. Muvaffaqiyatda uf va jadval metadata'si yangilanadi."""
    options = read_options(uf.import_options)
    if mode == "import":
        specs = [ColumnSpec.from_dict(c) for c in uf.import_options.get("columns", [])]
    else:
        specs = specs_for_update(source_path, uf, options)
    if not any(not s.skip for s in specs):
        raise FileParseError("Import qilinadigan ustun yo'q")
    names = [s.name for s in specs if not s.skip]
    if len(set(names)) != len(names):
        raise FileParseError("Ustun nomlari takrorlanmasligi kerak")

    table = db.get(DbTable, uf.table_id) if uf.table_id else None
    if mode in ("replace", "append") and table is not None:
        existing = [c.name for c in table.columns if c.is_active]
        missing = [n for n in existing if n not in names]
        extra = [n for n in names if n not in existing]
        if missing or extra:
            raise ColumnsMismatchError(missing, extra)

    final = storage.duckdb_path(uf.id)
    final.parent.mkdir(parents=True, exist_ok=True)
    work = final.with_name(f"{uf.id}.{uuid.uuid4().hex[:8]}.tmp")
    tmp_db = work.with_suffix(".duckdb")
    tmp_csv = work.with_suffix(".csv")
    try:
        if progress:
            progress(5)
        stats = write_clean_csv(source_path, uf, options, specs, tmp_csv, progress)
        if stats.rows == 0 and mode != "append":
            raise FileParseError("Faylda ma'lumot qatorlari topilmadi")
        active = [s for s in specs if not s.skip]
        columns = {s.name: _duck_type(s, stats) for s in active}
        dropped: list[str] = []

        if mode == "append":
            shutil.copyfile(final, tmp_db)
            con = duckdb.connect(str(tmp_db))
            try:
                current = {r[0]: r[1] for r in con.execute(f"DESCRIBE {storage.DUCKDB_TABLE}").fetchall()}
                for name, new_type in columns.items():
                    if current.get(name) == "BIGINT" and new_type == "DOUBLE":
                        con.execute(f"ALTER TABLE {storage.DUCKDB_TABLE} ALTER {_q(name)} TYPE DOUBLE")
                        current[name] = "DOUBLE"
                select_list = ", ".join(f"TRY_CAST({_q(n)} AS {current[n]})" for n in columns)
                con.execute(
                    f"INSERT INTO {storage.DUCKDB_TABLE} ({', '.join(_q(n) for n in columns)}) "
                    f"SELECT {select_list} FROM {_read_csv_sql(tmp_csv, columns)}"
                )
                con.execute("CHECKPOINT")
            finally:
                con.close()
        else:
            con = duckdb.connect(str(tmp_db))
            try:
                con.execute(f"CREATE TABLE {storage.DUCKDB_TABLE} AS SELECT * FROM {_read_csv_sql(tmp_csv, columns)}")
                # Butunlay bo'sh ustunlar o'chiriladi (TZ: tozalash qoidalari)
                counts = con.execute(
                    "SELECT " + ", ".join(f"count({_q(n)})" for n in columns) + f" FROM {storage.DUCKDB_TABLE}"
                ).fetchone()
                assert counts is not None
                dropped = [n for n, c in zip(columns, counts, strict=True) if c == 0]
                if dropped and len(dropped) < len(columns) and mode == "import":
                    for name in dropped:
                        con.execute(f"ALTER TABLE {storage.DUCKDB_TABLE} DROP COLUMN {_q(name)}")
                else:
                    dropped = []
                con.execute("CHECKPOINT")
            finally:
                con.close()
        if progress:
            progress(85)
        os.replace(tmp_db, final)
    finally:
        tmp_csv.unlink(missing_ok=True)
        tmp_db.unlink(missing_ok=True)
        tmp_db.with_suffix(".duckdb.wal").unlink(missing_ok=True)

    if mode == "import":
        uf.import_options = {
            **uf.import_options,
            "columns": [{**_spec_dict(s), "skip": s.skip or s.name in dropped} for s in specs],
        }
    else:
        uf.import_options = {**uf.import_options, "columns": [_spec_dict(s) for s in specs]}

    table = _sync_table_metadata(db, uf, files_source, {s.name: s for s in specs if not s.skip})
    warnings = _warnings(stats, dropped)
    uf.status = FileStatus.READY
    uf.error = None
    uf.table_id = table.id
    uf.row_count = table.row_estimate
    uf.warnings = warnings if mode != "append" else [*uf.warnings, *warnings]
    return {"rows_imported": stats.rows, "row_count": uf.row_count, "warnings": warnings, "table_id": str(table.id)}


def _spec_dict(spec: ColumnSpec) -> dict[str, Any]:
    return {
        "index": spec.index,
        "name": spec.name,
        "type": spec.type.value,
        "date_format": spec.date_format,
        "skip": spec.skip,
    }


def _warnings(stats: ConvertStats, dropped: list[str]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for name, count in stats.failed.items():
        if count:
            result.append(
                {"code": "values_not_parsed", "column": name, "count": count, "message": f"{count} ta qiymat o'qilmadi"}
            )
    if dropped:
        result.append(
            {
                "code": "empty_columns_dropped",
                "columns": dropped,
                "message": f"{len(dropped)} ta bo'sh ustun o'chirildi",
            }
        )
    if stats.truncated_rows:
        result.append(
            {
                "code": "extra_cells_ignored",
                "count": stats.truncated_rows,
                "message": f"{stats.truncated_rows} ta qatordagi ortiqcha kataklar tashlandi",
            }
        )
    return result


def _sync_table_metadata(
    db: Session, uf: UploadedFile, files_source: DataSource, specs: dict[str, ColumnSpec]
) -> DbTable:
    """DuckDB jadvalini db_tables/db_columns ga yozadi: turlar, statistika va filtr qiymatlari."""
    table = db.get(DbTable, uf.table_id) if uf.table_id else None
    if table is None:
        table = DbTable(
            data_source_id=files_source.id, schema="files", name=uf.table_name or str(uf.id), type=TableType.TABLE
        )
        db.add(table)
    table.is_active = True

    con = duckdb.connect(str(storage.duckdb_path(uf.id)), read_only=True)
    try:
        described = con.execute(f"DESCRIBE {storage.DUCKDB_TABLE}").fetchall()
        total = con.execute(f"SELECT count(*) FROM {storage.DUCKDB_TABLE}").fetchone()
        row_count = int(total[0]) if total else 0
        by_name = {c.name: c for c in table.columns}
        seen = set()
        for position, (name, duck_type, *_rest) in enumerate(described):
            spec = specs.get(name)
            semantic = _SEMANTIC[spec.type] if spec else SemanticType.STRING
            col = by_name.get(name)
            if col is None:
                col = DbColumn(name=name, position=position, db_type=duck_type, semantic_type=semantic, stats={})
                table.columns.append(col)
            col.db_type = duck_type
            col.semantic_type = semantic
            col.position = position
            col.is_active = True
            seen.add(name)
            _column_stats(con, col, row_count)
        for col in table.columns:
            if col.name not in seen:
                col.is_active = False
    finally:
        con.close()
    table.row_estimate = row_count
    db.flush()
    return table


def _column_stats(con: duckdb.DuckDBPyConnection, col: DbColumn, total: int) -> None:
    c = _q(col.name)
    minmax = col.semantic_type in (SemanticType.NUMBER, SemanticType.DATE, SemanticType.DATETIME)
    select = f"count({c}), count(DISTINCT {c})" + (f", min({c}), max({c})" if minmax else "")
    row = con.execute(f"SELECT {select} FROM {storage.DUCKDB_TABLE}").fetchone()
    assert row is not None
    nonnull, distinct_count = int(row[0]), int(row[1])
    stats: dict[str, Any] = {
        "row_count": total,
        "null_count": total - nonnull,
        "null_percent": round((total - nonnull) / total * 100, 2) if total else 0.0,
        "distinct_count": distinct_count,
    }
    if minmax:
        stats["min"], stats["max"] = to_jsonable(row[2]), to_jsonable(row[3])
    col.stats = stats
    col.cached_values = None
    if col.semantic_type in (SemanticType.STRING, SemanticType.BOOLEAN) and distinct_count <= CACHED_VALUES_LIMIT:
        values = con.execute(
            f"SELECT DISTINCT {c} FROM {storage.DUCKDB_TABLE} WHERE {c} IS NOT NULL "
            f"ORDER BY 1 LIMIT {CACHED_VALUES_LIMIT}"
        ).fetchall()
        col.cached_values = [to_jsonable(v[0]) for v in values]
        if col.semantic_type == SemanticType.STRING and 0 < distinct_count <= CATEGORY_MAX_DISTINCT:
            col.semantic_type = SemanticType.CATEGORY


def preview_file_table(file_id: uuid.UUID, limit: int = 100) -> tuple[list[str], list[list[Any]]]:
    con = duckdb.connect(str(storage.duckdb_path(file_id)), read_only=True)
    try:
        result = con.execute(f"SELECT * FROM {storage.DUCKDB_TABLE} LIMIT {int(limit)}")
        names = [d[0] for d in result.description]
        rows = [[to_jsonable(v) for v in row] for row in result.fetchall()]
    finally:
        con.close()
    return names, rows


def mark_failed(uf: UploadedFile, error: str) -> None:
    uf.status = FileStatus.FAILED if uf.table_id is None else FileStatus.READY
    uf.error = error
