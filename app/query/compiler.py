"""query_spec -> SQLAlchemy Core Select.

Foydalanuvchi qiymatlari faqat parametr sifatida bog'lanadi (SQL injection himoyasi); ustun nomlari
metadata'dagi ro'yxatdan tekshiriladi. SELECT va GROUP BY'da takrorlanadigan ifodalardagi o'zgarmaslar
literal_column bilan yoziladi: aks holda baza ularni ikki xil ifoda deb hisoblaydi.

flavor: "postgresql", "mysql", "mssql", "sqlite" (testlar) yoki "duckdb".
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import sqlalchemy as sa
from sqlalchemy.sql import ColumnElement, FromClause, Select
from sqlalchemy.types import TypeEngine, UserDefinedType

from app.core.errors import AppError, ErrorCode
from app.datasources.models import SemanticType
from app.query.spec import AggFunc, Aggregation, Condition, FilterOp, GroupBy, OrGroup, QuerySpec

NUMBER = SemanticType.NUMBER
DATES = (SemanticType.DATE, SemanticType.DATETIME)

_NULL_OPS = {FilterOp.IS_NULL, FilterOp.NOT_NULL}
_COMPARE = {FilterOp.EQ, FilterOp.NE, FilterOp.GT, FilterOp.GTE, FilterOp.LT, FilterOp.LTE, FilterOp.BETWEEN}
_RELATIVE = {FilterOp.LAST_DAYS, FilterOp.LAST_MONTHS, FilterOp.THIS_MONTH, FilterOp.THIS_YEAR}
_ALLOWED_OPS: dict[SemanticType, set[FilterOp]] = {
    SemanticType.NUMBER: _COMPARE | {FilterOp.IN},
    SemanticType.ID: _COMPARE | {FilterOp.IN},
    SemanticType.STRING: {FilterOp.EQ, FilterOp.NE, FilterOp.IN, FilterOp.CONTAINS, FilterOp.STARTS_WITH},
    SemanticType.CATEGORY: {FilterOp.EQ, FilterOp.NE, FilterOp.IN, FilterOp.CONTAINS, FilterOp.STARTS_WITH},
    SemanticType.DATE: _COMPARE | _RELATIVE,
    SemanticType.DATETIME: _COMPARE | _RELATIVE,
    SemanticType.BOOLEAN: {FilterOp.EQ, FilterOp.NE},
    SemanticType.OTHER: set(),
}
_MAX_LIST = 1000


@dataclass(frozen=True)
class OutputColumn:
    name: str
    type: SemanticType


def invalid(message: str, **details: Any) -> AppError:
    return AppError(ErrorCode.VALIDATION_ERROR, message, 422, details=details)


class _Untyped(UserDefinedType):
    """Matn qiymati turisiz bog'lanadi: baza turini ustundan aniqlaydi (enum, uuid ham ishlaydi)."""

    cache_ok = True

    def literal_processor(self, dialect: Any):  # type: ignore[no-untyped-def]
        def render(value: Any) -> str:
            text = str(value).replace("'", "''")
            if dialect.name == "mysql":
                text = text.replace("\\", "\\\\")
            return f"N'{text}'" if dialect.name == "mssql" else f"'{text}'"

        return render


def _lit(value: str) -> ColumnElement:
    return sa.literal_column(value)


# ---------------------------------------------------------------- Qiymatlar


def _number(value: Any) -> tuple[Any, TypeEngine]:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise invalid("Son kutilgan", value=value)
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise invalid("Son kutilgan", value=value) from exc
    if not number.is_finite():
        raise invalid("Son kutilgan", value=str(value))
    if number == number.to_integral_value() and abs(number) < 2**63:
        return int(number), sa.BigInteger()
    return number, sa.Numeric()


def _date(value: Any) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise invalid("Sana YYYY-MM-DD ko'rinishida bo'lishi kerak", value=value) from exc


def _bind(value: Any, semantic: SemanticType) -> ColumnElement:
    if value is None:
        raise invalid("Filtr qiymati berilmagan")
    if semantic == NUMBER:
        number, type_ = _number(value)
        return sa.bindparam(None, number, type_=type_)
    if semantic == SemanticType.BOOLEAN:
        if not isinstance(value, bool):
            raise invalid("true yoki false kutilgan", value=value)
        return sa.bindparam(None, value, type_=sa.Boolean())
    if semantic == SemanticType.ID and isinstance(value, int) and not isinstance(value, bool):
        return sa.bindparam(None, value, type_=sa.BigInteger())
    if isinstance(value, dict | list):
        raise invalid("Qiymat oddiy bo'lishi kerak")
    return sa.bindparam(None, str(value), type_=_Untyped())


def _list(value: Any, *, size: int | None = None) -> list[Any]:
    if not isinstance(value, list) or not value or len(value) > _MAX_LIST or (size and len(value) != size):
        raise invalid(f"{size} ta qiymatli ro'yxat kutilgan" if size else "Bo'sh bo'lmagan ro'yxat kutilgan")
    return value


# ---------------------------------------------------------------- Filtrlar


def _months_back(today: date, months: int) -> date:
    index = today.year * 12 + today.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


def _date_value(value: date | datetime, semantic: SemanticType) -> ColumnElement:
    if semantic == SemanticType.DATE:
        return sa.bindparam(None, value, type_=sa.Date())
    if not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    return sa.bindparam(None, value, type_=sa.DateTime())


def _date_range(column: ColumnElement, start: date, end: date, semantic: SemanticType) -> ColumnElement:
    """[start, end) oralig'i."""
    return sa.and_(column >= _date_value(start, semantic), column < _date_value(end, semantic))


def _relative(column: ColumnElement, cond: Condition, semantic: SemanticType, today: date) -> ColumnElement:
    tomorrow = today + timedelta(days=1)
    if cond.op == FilterOp.THIS_MONTH:
        return _date_range(column, today.replace(day=1), tomorrow, semantic)
    if cond.op == FilterOp.THIS_YEAR:
        return _date_range(column, date(today.year, 1, 1), tomorrow, semantic)
    n = cond.value
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 3650:
        raise invalid("1 dan 3650 gacha butun son kutilgan", value=n)
    if cond.op == FilterOp.LAST_DAYS:
        return _date_range(column, today - timedelta(days=n - 1), tomorrow, semantic)
    return _date_range(column, _months_back(today, n - 1), tomorrow, semantic)


def _day_or_moment(value: Any) -> date | datetime:
    """'2024-01-05' butun kun, '2024-01-05T10:00' aniq vaqt."""
    text = str(value)
    if len(text) == 10:
        return _date(text)
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise invalid("Sana yoki sana-vaqt kutilgan", value=value) from exc


def _date_compare(column: ColumnElement, cond: Condition, semantic: SemanticType) -> ColumnElement:
    if cond.op == FilterOp.BETWEEN:
        first, last = _list(cond.value, size=2)
        return sa.and_(
            _date_compare(column, Condition(column=cond.column, op=FilterOp.GTE, value=first), semantic),
            _date_compare(column, Condition(column=cond.column, op=FilterOp.LTE, value=last), semantic),
        )
    value = _date(cond.value) if semantic == SemanticType.DATE else _day_or_moment(cond.value)
    # Sana-vaqt ustunida vaqtsiz sana butun kunni bildiradi
    if semantic == SemanticType.DATETIME and not isinstance(value, datetime):
        start = _date_value(value, semantic)
        end = _date_value(value + timedelta(days=1), semantic)
        return {
            FilterOp.EQ: sa.and_(column >= start, column < end),
            FilterOp.NE: sa.or_(column < start, column >= end),
            FilterOp.GT: column >= end,
            FilterOp.GTE: column >= start,
            FilterOp.LT: column < start,
            FilterOp.LTE: column < end,
        }[cond.op]
    bound = _date_value(value, semantic)
    return {
        FilterOp.EQ: column == bound,
        FilterOp.NE: column != bound,
        FilterOp.GT: column > bound,
        FilterOp.GTE: column >= bound,
        FilterOp.LT: column < bound,
        FilterOp.LTE: column <= bound,
    }[cond.op]


def _condition(column: ColumnElement, cond: Condition, semantic: SemanticType, today: date) -> ColumnElement:
    if cond.op == FilterOp.IS_NULL:
        return column.is_(None)
    if cond.op == FilterOp.NOT_NULL:
        return column.is_not(None)
    if cond.op not in _ALLOWED_OPS[semantic]:
        raise invalid(f"'{cond.column}' ({semantic.value}) ustunida {cond.op.value} ishlamaydi")
    if cond.op in _RELATIVE:
        return _relative(column, cond, semantic, today)
    if semantic in DATES:
        return _date_compare(column, cond, semantic)
    if cond.op in (FilterOp.CONTAINS, FilterOp.STARTS_WITH):
        if not isinstance(cond.value, str) or not cond.value:
            raise invalid("Matn kutilgan", value=cond.value)
        # Katta-kichik harfga befarq; CAST enum ustunlari uchun
        haystack = sa.func.lower(sa.cast(column, sa.Unicode()))
        needle = cond.value.lower()
        if cond.op == FilterOp.CONTAINS:
            return haystack.contains(needle, autoescape=True)
        return haystack.startswith(needle, autoescape=True)
    if cond.op == FilterOp.IN:
        return column.in_([_bind(v, semantic) for v in _list(cond.value)])
    if cond.op == FilterOp.BETWEEN:
        first, last = _list(cond.value, size=2)
        return column.between(_bind(first, semantic), _bind(last, semantic))
    bound = _bind(cond.value, semantic)
    if cond.op == FilterOp.EQ:
        return column == bound
    if cond.op == FilterOp.NE:
        return column != bound
    if cond.op == FilterOp.GT:
        return column > bound
    if cond.op == FilterOp.GTE:
        return column >= bound
    if cond.op == FilterOp.LT:
        return column < bound
    return column <= bound


# ---------------------------------------------------------------- Sana qadami va agregatlar


def _truncate(column: ColumnElement, step: str, flavor: str) -> ColumnElement:
    if flavor in ("postgresql", "duckdb"):
        return sa.cast(sa.func.date_trunc(_lit(f"'{step}'"), column), sa.Date())
    if flavor == "sqlite":
        modifiers = {
            "day": [],
            "week": ["'weekday 0'", "'-6 days'"],
            "month": ["'start of month'"],
            "year": ["'start of year'"],
        }
        if step == "quarter":
            month = sa.cast(sa.func.strftime(_lit("'%m'"), column), sa.Integer())
            back = sa.cast((month - _lit("1")) % _lit("3"), sa.String())
            return sa.func.date(column, _lit("'start of month'"), _lit("'-'") + back + _lit("' months'"))
        return sa.func.date(column, *[_lit(m) for m in modifiers[step]])
    if flavor == "mysql":
        day = sa.func.date(column)
        if step == "day":
            return day
        if step == "week":
            return sa.func.timestampadd(_lit("DAY"), -sa.func.weekday(column), day)
        if step == "month":
            return sa.func.timestampadd(_lit("DAY"), _lit("1") - sa.func.dayofmonth(column), day)
        first = sa.func.makedate(sa.func.year(column), _lit("1"))
        if step == "year":
            return first
        return sa.func.timestampadd(_lit("QUARTER"), sa.func.quarter(column) - _lit("1"), first)
    if flavor == "mssql":
        if step == "day":
            return sa.cast(column, sa.Date())
        if step == "week":  # hafta dushanbadan, server DATEFIRST sozlamasidan qat'i nazar
            offset = (sa.func.datepart(_lit("weekday"), column) + _lit("@@DATEFIRST") - _lit("2")) % _lit("7")
            return sa.func.dateadd(_lit("day"), -offset, sa.cast(column, sa.Date()))
        year = sa.func.year(column)
        if step == "month":
            return sa.func.datefromparts(year, sa.func.month(column), _lit("1"))
        if step == "year":
            return sa.func.datefromparts(year, _lit("1"), _lit("1"))
        quarter = sa.func.datepart(_lit("quarter"), column)
        return sa.func.datefromparts(year, (quarter - _lit("1")) * _lit("3") + _lit("1"), _lit("1"))
    raise invalid("Bu baza uchun sana bo'yicha guruhlash qo'llab-quvvatlanmaydi")


def _aggregate(
    agg: Aggregation, column: ColumnElement | None, semantic: SemanticType | None, flavor: str
) -> tuple[ColumnElement, SemanticType]:
    if agg.func == AggFunc.COUNT:
        return (sa.func.count() if column is None else sa.func.count(column)), NUMBER
    assert column is not None and semantic is not None
    if agg.func == AggFunc.COUNT_DISTINCT:
        return sa.func.count(sa.distinct(column)), NUMBER
    if agg.func in (AggFunc.MIN, AggFunc.MAX):
        if semantic in (SemanticType.BOOLEAN, SemanticType.OTHER):
            raise invalid(f"{agg.func.value} '{agg.column}' ustunida ishlamaydi")
        func = sa.func.min if agg.func == AggFunc.MIN else sa.func.max
        return func(column), semantic
    if semantic != NUMBER:
        raise invalid(f"{agg.func.value} faqat son ustunida ishlaydi", column=agg.column)
    if agg.func == AggFunc.SUM:
        return sa.func.sum(column), NUMBER
    if agg.func == AggFunc.AVG:
        # MSSQL butun sonlar o'rtachasini butun qaytaradi
        return sa.func.avg(sa.cast(column, sa.Float()) if flavor == "mssql" else column), NUMBER
    if flavor == "duckdb":
        return sa.func.median(column), NUMBER
    if flavor == "postgresql":
        return sa.func.percentile_cont(_lit("0.5")).within_group(column), NUMBER
    raise invalid("median bu bazada qo'llab-quvvatlanmaydi")


# ---------------------------------------------------------------- Kompilyatsiya


def _unique(name: str, taken: set[str]) -> str:
    candidate, n = name, 2
    while candidate.lower() in taken:
        candidate, n = f"{name}_{n}", n + 1
    taken.add(candidate.lower())
    return candidate


def compile_spec(
    spec: QuerySpec,
    source: FromClause,
    columns: dict[str, SemanticType],
    *,
    flavor: str,
    limit: int | None,
    today: date,
) -> tuple[Select, list[OutputColumn]]:
    """columns: manbaning ustunlari {nom: semantik tur}; source.c shu nomlarni o'z ichiga oladi."""

    def col(name: str) -> tuple[ColumnElement, SemanticType]:
        if name not in columns:
            raise invalid(f"Ustun topilmadi: {name}", column=name)
        return source.c[name], columns[name]

    taken: set[str] = set()
    selected: dict[str, ColumnElement] = {}
    output: list[OutputColumn] = []

    def add(name: str, expression: ColumnElement, semantic: SemanticType) -> ColumnElement:
        alias = _unique(name, taken)
        labeled = expression.label(alias)
        selected[alias] = labeled
        output.append(OutputColumn(alias, semantic))
        return labeled

    groups: list[ColumnElement] = []
    if spec.aggregations or spec.group_by:
        for group in spec.group_by:
            expression, semantic = col(group.column)
            groups.append(add(*_group_column(group, expression, semantic, flavor)))
        for agg in spec.aggregations:
            expression_or_none, semantic_or_none = col(agg.column) if agg.column else (None, None)
            expression, semantic = _aggregate(agg, expression_or_none, semantic_or_none, flavor)
            add(f"{agg.func.value}_{agg.column}" if agg.column else agg.func.value, expression, semantic)
    else:
        names = spec.columns if spec.columns is not None else list(columns)
        if not names:
            raise invalid("Ko'rsatiladigan ustun yo'q")
        for name in names:
            expression, semantic = col(name)
            add(name, expression, semantic)

    query = sa.select(*selected.values()).select_from(source)
    for item in spec.filters:
        conditions = item.any_of if isinstance(item, OrGroup) else [item]
        clauses = []
        for cond in conditions:
            expression, semantic = col(cond.column)
            clauses.append(_condition(expression, cond, semantic, today))
        query = query.where(sa.or_(*clauses))
    if groups:
        query = query.group_by(*groups)
    for order in spec.order_by:
        if order.by not in selected:
            raise invalid(f"Saralash ustuni natijada yo'q: {order.by}", available=list(selected))
        labeled = selected[order.by]
        query = query.order_by(labeled.desc() if order.direction == "desc" else labeled.asc())
    return query.limit(limit), output


def _group_column(
    group: GroupBy, expression: ColumnElement, semantic: SemanticType, flavor: str
) -> tuple[str, ColumnElement, SemanticType]:
    if semantic == SemanticType.OTHER:
        raise invalid(f"'{group.column}' bo'yicha guruhlab bo'lmaydi")
    if group.step is None:
        return group.column, expression, semantic
    if semantic not in DATES:
        raise invalid("Qadam faqat sana ustuni uchun", column=group.column)
    return group.column, _truncate(expression, group.step, flavor), SemanticType.DATE


def suggest_viz(spec: QuerySpec, output: list[OutputColumn], row_count: int) -> str:
    """TZ: 1 qator va 1 son -> KPI; sana bo'yicha -> line; kategoriya bo'yicha -> bar; aks holda jadval."""
    if row_count == 1 and len(output) == 1 and output[0].type == NUMBER:
        return "kpi"
    if spec.group_by and spec.aggregations:
        return "line" if output[0].type in DATES else "bar"
    return "table"
