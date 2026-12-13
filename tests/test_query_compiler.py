"""query_spec kompilyatori: natijalar xotiradagi SQLite va DuckDB'da tekshiriladi, boshqa dialektlar matnda."""

import uuid
from collections.abc import Generator
from datetime import date
from typing import Any

import duckdb
import pytest
import sqlalchemy as sa
from sqlalchemy import Connection
from sqlalchemy.dialects import mssql, mysql, postgresql

from app.core.errors import AppError
from app.datasources.models import SemanticType as T
from app.query.compiler import compile_spec, suggest_viz
from app.query.spec import QuerySpec

TODAY = date(2024, 3, 15)
COLUMNS = {
    "id": T.ID,
    "city": T.CATEGORY,
    "name": T.STRING,
    "amount": T.NUMBER,
    "day": T.DATE,
    "at": T.DATETIME,
    "active": T.BOOLEAN,
    "blob": T.OTHER,
}
ROWS = [
    # id, city, name, amount, day, at, active
    (1, "Toshkent", "Olma 100%", 10, "2023-03-20", "2023-03-20 09:00:00", 1),
    (2, "Toshkent", "Nok", 20, "2024-01-05", "2024-01-05 23:59:00", 0),
    (3, "Samarqand", "olma", 30, "2024-02-29", "2024-02-29 00:00:00", 1),
    (4, None, "Uzum_x", 40, "2024-03-15", "2024-03-15 12:00:00", None),
    (5, "Buxoro", "Anor", 50, "2024-03-16", "2024-03-16 00:00:00", 1),
]


@pytest.fixture()
def conn() -> Generator[Connection, None, None]:
    engine = sa.create_engine("sqlite://")
    with engine.connect() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE sales (id INTEGER, city TEXT, name TEXT, amount NUMERIC, day DATE, at DATETIME, "
            "active BOOLEAN, blob BLOB)"
        )
        for row in ROWS:
            values = (*row[:5], row[5] + ".000000", row[6])  # SQLAlchemy'ning SQLite sana-vaqt ko'rinishi
            connection.exec_driver_sql("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", values)
        yield connection
    engine.dispose()


def build(spec: dict[str, Any], flavor: str = "sqlite", limit: int | None = 100) -> Any:
    source = sa.table("sales", *[sa.column(n) for n in COLUMNS])
    parsed = QuerySpec.model_validate({"source": {"table_id": str(uuid.uuid4())}, **spec})
    return compile_spec(parsed, source, COLUMNS, flavor=flavor, limit=limit, today=TODAY)


def run(conn: Connection, spec: dict[str, Any]) -> list[tuple]:
    return [tuple(row) for row in conn.execute(build(spec)[0])]


def ids(conn: Connection, *filters: dict[str, Any]) -> list[int]:
    spec = {"columns": ["id"], "filters": list(filters), "order_by": [{"by": "id"}]}
    return [row[0] for row in run(conn, spec)]


def f(column: str, op: str, value: Any = None) -> dict[str, Any]:
    return {"column": column, "op": op, "value": value}


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (f("amount", "eq", 20), [2]),
        (f("amount", "ne", 20), [1, 3, 4, 5]),
        (f("amount", "gt", "30"), [4, 5]),
        (f("amount", "gte", 30), [3, 4, 5]),
        (f("amount", "lt", 20), [1]),
        (f("amount", "lte", 20.5), [1, 2]),
        (f("amount", "between", [20, 40]), [2, 3, 4]),
        (f("amount", "in", [10, 50]), [1, 5]),
        (f("id", "in", [2]), [2]),
        (f("city", "eq", "Toshkent"), [1, 2]),
        (f("city", "in", ["Buxoro", "Samarqand"]), [3, 5]),
        (f("city", "is_null"), [4]),
        (f("city", "not_null"), [1, 2, 3, 5]),
        (f("name", "contains", "OLMA"), [1, 3]),
        (f("name", "contains", "100%"), [1]),
        (f("name", "contains", "_"), [4]),
        (f("name", "starts_with", "uz"), [4]),
        (f("name", "eq", "x' OR '1'='1"), []),
        (f("active", "eq", True), [1, 3, 5]),
        (f("day", "eq", "2024-01-05"), [2]),
        (f("day", "lt", "2024-01-05"), [1]),
        (f("day", "between", ["2024-01-05", "2024-02-29"]), [2, 3]),
        (f("at", "eq", "2024-01-05"), [2]),
        (f("at", "ne", "2024-01-05"), [1, 3, 4, 5]),
        (f("at", "lte", "2024-01-05"), [1, 2]),
        (f("at", "gt", "2024-01-05"), [3, 4, 5]),
        (f("at", "gte", "2024-03-15T12:00:00"), [4, 5]),
        (f("at", "between", ["2024-01-05", "2024-02-29"]), [2, 3]),
        (f("day", "this_month"), [4]),
        (f("day", "this_year"), [2, 3, 4]),
        (f("day", "last_days", 16), [3, 4]),
        (f("day", "last_months", 3), [2, 3, 4]),
        (f("at", "last_months", 13), [1, 2, 3, 4]),
    ],
)
def test_filters(conn: Connection, condition: dict[str, Any], expected: list[int]) -> None:
    assert ids(conn, condition) == expected


def test_filters_are_and_with_one_or_level(conn: Connection) -> None:
    either = {"any_of": [f("city", "eq", "Buxoro"), f("amount", "lt", 20)]}
    assert ids(conn, either) == [1, 5]
    assert ids(conn, either, f("active", "eq", True), f("amount", "gt", 10)) == [5]


@pytest.mark.parametrize(
    "condition",
    [
        f("missing", "eq", 1),
        f("amount", "contains", "1"),
        f("blob", "eq", 1),
        f("amount", "eq", "abc"),
        f("amount", "eq", True),
        f("amount", "eq", "NaN"),
        f("amount", "eq"),
        f("amount", "between", [1]),
        f("amount", "in", []),
        f("active", "eq", "ha"),
        f("name", "eq", ["a"]),
        f("name", "contains", 5),
        f("day", "eq", "05.01.2024"),
        f("at", "eq", "kecha-kunduzi"),
        f("day", "last_days", 0),
        f("day", "last_days", "7"),
    ],
)
def test_invalid_filters(condition: dict[str, Any]) -> None:
    with pytest.raises(AppError):
        build({"filters": [condition]})


def test_aggregations_and_grouping(conn: Connection) -> None:
    spec = {
        "group_by": [{"column": "city"}],
        "aggregations": [
            {"func": "count"},
            {"func": "sum", "column": "amount"},
            {"func": "count_distinct", "column": "name"},
            {"func": "max", "column": "day"},
        ],
        "filters": [f("city", "not_null")],
        "order_by": [{"by": "sum_amount", "direction": "desc"}, {"by": "city"}],
    }
    query, output = build(spec)
    assert [c.name for c in output] == ["city", "count", "sum_amount", "count_distinct_name", "max_day"]
    assert [c.type for c in output] == [T.CATEGORY, T.NUMBER, T.NUMBER, T.NUMBER, T.DATE]
    assert [tuple(r)[:3] for r in conn.execute(query)] == [
        ("Buxoro", 1, 50),
        ("Samarqand", 1, 30),
        ("Toshkent", 2, 30),
    ]
    total, _ = build({"aggregations": [{"func": "avg", "column": "amount"}, {"func": "min", "column": "amount"}]})
    assert tuple(conn.execute(total).one()) == (30, 10)


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("day", "2024-02-29"),
        ("week", "2024-02-26"),
        ("month", "2024-02-01"),
        ("quarter", "2024-01-01"),
        ("year", "2024-01-01"),
    ],
)
def test_date_steps(conn: Connection, step: str, expected: str) -> None:
    spec = {
        "group_by": [{"column": "day", "step": step}],
        "aggregations": [{"func": "count"}],
        "filters": [f("day", "eq", "2024-02-29")],
    }
    assert run(conn, spec) == [(expected, 1)]


@pytest.mark.parametrize(
    "spec",
    [
        {"group_by": [{"column": "city", "step": "month"}]},
        {"group_by": [{"column": "blob"}]},
        {"aggregations": [{"func": "sum", "column": "name"}]},
        {"aggregations": [{"func": "min", "column": "active"}]},
        {"aggregations": [{"func": "median", "column": "amount"}]},  # SQLite'da median yo'q
        {"columns": []},
        {"order_by": [{"by": "missing"}]},
    ],
)
def test_invalid_specs(spec: dict[str, Any]) -> None:
    with pytest.raises(AppError):
        build(spec)


@pytest.mark.parametrize(
    "spec",
    [
        {"source": {}},
        {"source": {"table_id": str(uuid.uuid4()), "question_id": str(uuid.uuid4())}},
        {"aggregations": [{"func": "sum"}]},
        {"columns": ["id"], "aggregations": [{"func": "count"}]},
        {"limit": 10_001},
        {"group_by": [{"column": "a"}, {"column": "b"}, {"column": "c"}]},
        {"join": "x"},
    ],
)
def test_spec_validation(spec: dict[str, Any]) -> None:
    with pytest.raises(ValueError):  # pydantic ValidationError
        QuerySpec.model_validate({"source": {"table_id": str(uuid.uuid4())}, **spec})


def test_values_are_bound_not_inlined() -> None:
    query, _ = build({"filters": [f("name", "eq", "x'; DROP TABLE sales; --")]})
    assert "DROP" not in str(query)


DIALECTS = {"postgresql": postgresql.dialect(), "mysql": mysql.dialect(), "mssql": mssql.dialect()}


@pytest.mark.parametrize("flavor", ["postgresql", "mysql", "mssql"])
@pytest.mark.parametrize("step", ["day", "week", "month", "quarter", "year"])
def test_date_steps_have_no_bound_constants(flavor: str, step: str) -> None:
    """SELECT va GROUP BY'dagi ifoda parametrsiz bo'lishi kerak, aks holda baza ularni har xil deb biladi."""
    query, _ = build(
        {"group_by": [{"column": "day", "step": step}], "aggregations": [{"func": "count"}]},
        flavor=flavor,
        limit=None,
    )
    assert not query.compile(dialect=DIALECTS[flavor]).params


def test_dialect_specific_functions() -> None:
    median = {"aggregations": [{"func": "median", "column": "amount"}]}
    assert "WITHIN GROUP" in str(build(median, "postgresql")[0])
    assert "median" in str(build(median, "duckdb")[0])
    for flavor in ("mysql", "mssql"):
        with pytest.raises(AppError):
            build(median, flavor)
    average = {"aggregations": [{"func": "avg", "column": "amount"}]}
    assert "CAST" in str(build(average, "mssql")[0])
    with pytest.raises(AppError):
        build({"group_by": [{"column": "day", "step": "day"}]}, "oracle")


def test_duckdb_runs_compiled_sql() -> None:
    con = duckdb.connect()
    con.execute("CREATE TABLE sales (amount DOUBLE, day DATE, name VARCHAR)")
    con.execute("INSERT INTO sales VALUES (10, '2024-01-10', 'Olma'), (30, '2024-01-20', 'olma')")
    query, _ = build(
        {
            "group_by": [{"column": "day", "step": "month"}],
            "aggregations": [{"func": "median", "column": "amount"}],
            "filters": [f("name", "contains", "OL"), f("day", "gte", "2024-01-01"), f("amount", "lt", 100)],
        },
        flavor="duckdb",
    )
    compiled = query.compile(
        dialect=postgresql.dialect(paramstyle="numeric_dollar"), compile_kwargs={"render_postcompile": True}
    )
    params = [compiled.params[name] for name in compiled.positiontup or []]
    assert con.execute(str(compiled), params).fetchall() == [(date(2024, 1, 1), 20.0)]
    con.close()


def test_suggested_visualisation() -> None:
    def suggest(spec: dict[str, Any], rows: int) -> str:
        parsed = QuerySpec.model_validate({"source": {"table_id": str(uuid.uuid4())}, **spec})
        _, output = build(spec, "duckdb")
        return suggest_viz(parsed, output, rows)

    count = [{"func": "count"}]
    assert suggest({"aggregations": count}, 1) == "kpi"
    assert suggest({"aggregations": count, "group_by": [{"column": "day", "step": "month"}]}, 5) == "line"
    assert suggest({"aggregations": count, "group_by": [{"column": "city"}]}, 5) == "bar"
    assert suggest({}, 5) == "table"
