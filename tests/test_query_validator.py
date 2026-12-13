"""SQL tekshiruvchi: faqat SELECT, bitta buyruq, xavfli funksiyalar, limit qo'shish."""

import pytest

from app.core.errors import AppError, ErrorCode
from app.datasources.models import SourceEngine
from app.query.validator import MAX_SQL_LENGTH, validate_sql

PG, MY, MS, DUCK = SourceEngine.POSTGRES, SourceEngine.MYSQL, SourceEngine.MSSQL, SourceEngine.FILES


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT 1;",
        "select * from t where a = 'DELETE FROM x; DROP'",
        "WITH x AS (SELECT 1 AS a) SELECT * FROM x",
        "SELECT a FROM t UNION ALL SELECT a FROM u",
        "SELECT a FROM t EXCEPT SELECT a FROM u",
        "(SELECT 1)",
        "SELECT pg_typeof(a), pg_size_pretty(b) FROM t",
        "SELECT date_trunc('month', d), count(*) FILTER (WHERE x > 0) FROM t GROUP BY 1",
    ],
)
def test_select_is_allowed(sql: str) -> None:
    validate_sql(sql, PG)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "   ",
        "-- faqat izoh",
        "DELETE FROM t",
        "DROP TABLE t",
        "UPDATE t SET a = 1",
        "INSERT INTO t VALUES (1)",
        "CREATE TABLE t (a int)",
        "ALTER TABLE t ADD b int",
        "TRUNCATE t",
        "GRANT SELECT ON t TO u",
        "SET statement_timeout = 0",
        "COMMIT",
        "VACUUM",
        "SELECT 1; DROP TABLE x",
        "SELECT 1; SELECT 2",
        "WITH a AS (DELETE FROM t RETURNING *) SELECT * FROM a",
        "WITH a AS (SELECT 1) DELETE FROM t",
        "SELECT * INTO new_table FROM t",
        "SELECT * FROM t FOR UPDATE",
        "SELECT ((",
        "SELECT set_config('default_transaction_read_only', 'off', false)",
        "SELECT pg_catalog.\"set_config\"('a', 'b', false)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT \"PG_READ_FILE\"('x')",
        "SELECT pg_sleep(100)",
        "SELECT * FROM dblink('host=x', 'DELETE FROM t') AS t(a int)",
        "SELECT query_to_xml('select 1', true, true, '')",
        "SELECT database_to_xml_and_xmlschema(true, true, '')",
        "SELECT * FROM crosstab2('select 1')",
        "SELECT http_get('http://169.254.169.254/')",
        "SELECT lo_export(1, '/tmp/x')",
        "SELECT nextval('s')",
        "SELECT 1 WHERE EXISTS (SELECT pg_terminate_backend(1))",
    ],
)
def test_postgres_rejected(sql: str) -> None:
    with pytest.raises(AppError) as info:
        validate_sql(sql, PG)
    assert info.value.code == ErrorCode.QUERY_NOT_ALLOWED


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT load_file('/etc/passwd')",
        "SELECT sleep(100)",
        "SELECT * FROM t INTO OUTFILE '/tmp/x'",
        # MySQL boshqa parserlar izoh deb o'qiydigan joyni bajaradi
        "SELECT 1 --1, load_file('/etc/passwd')",
        "SELECT 1 /* /* */ , load_file('x') -- */",
    ],
)
def test_mysql_rejected(sql: str) -> None:
    with pytest.raises(AppError):
        validate_sql(sql, MY)


def test_comments_never_reach_the_database() -> None:
    assert validate_sql("SELECT 1 /*!, load_file('x') */", MY).render() == "SELECT 1"
    assert "secret" not in validate_sql("SELECT 1 /* secret */ -- secret", PG).render()


@pytest.mark.parametrize(
    "sql",
    [
        "EXEC sp_who",
        "SELECT * FROM OPENROWSET('a', 'b', 'c')",
        "SELECT * FROM OPENQUERY(srv, 'select 1')",
        "SELECT * FROM sys.fn_xe_file_target_read_file('a', null, null, null)",
        "SELECT * FROM srv.db.dbo.t",
        "WAITFOR DELAY '00:01'",
    ],
)
def test_mssql_rejected(sql: str) -> None:
    with pytest.raises(AppError):
        validate_sql(sql, MS)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_text('/etc/passwd')",
        "SELECT * FROM read_csv('x.csv')",
        "SELECT * FROM glob('/*')",
        "SELECT * FROM duckdb_databases()",
        "SELECT * FROM parquet_scan('x')",
        "SELECT getenv('HOME')",
        "ATTACH 'x.db' AS y",
        "COPY t TO 'x.csv'",
        "PRAGMA database_list",
        "INSTALL httpfs",
    ],
)
def test_duckdb_rejected(sql: str) -> None:
    with pytest.raises(AppError):
        validate_sql(sql, DUCK)


def test_too_long_sql() -> None:
    with pytest.raises(AppError):
        validate_sql("SELECT '" + "a" * MAX_SQL_LENGTH + "'", PG)


def test_limit_is_added_only_when_missing() -> None:
    assert validate_sql("SELECT a FROM t;", PG).render(limit=11) == "SELECT a FROM t LIMIT 11"
    assert validate_sql("SELECT a FROM t LIMIT 5", PG).render(limit=11) == "SELECT a FROM t LIMIT 5"
    assert validate_sql("SELECT a FROM t UNION SELECT a FROM u", PG).render(limit=2).endswith("LIMIT 2")
    assert validate_sql("SELECT a FROM t", MS).render(limit=11) == "SELECT TOP 11 a FROM t"
    assert validate_sql("SELECT a FROM t", PG).render() == "SELECT a FROM t"


def test_subquery_drops_meaningless_order() -> None:
    assert validate_sql("SELECT a FROM t ORDER BY a", MS).render_subquery() == "SELECT a FROM t"
    assert "ORDER BY" in validate_sql("SELECT a FROM t ORDER BY a LIMIT 3", PG).render_subquery()


def test_table_refs_skip_ctes_and_functions() -> None:
    query = validate_sql("WITH x AS (SELECT * FROM a) SELECT * FROM x, files.b, generate_series(1, 2)", DUCK)
    assert sorted(query.table_refs()) == [("", "a"), ("files", "b")]
