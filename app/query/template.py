"""SQL savoldagi shablon teglari (TZ v2): `{{teg}}` va ixtiyoriy `[[ ... ]]` bloklar.

    SELECT * FROM sales WHERE 1=1 [[AND region_code IN ({{viloyat}})]]

- Blok ichidagi teglarning hammasiga qiymat berilgan bo'lsa blok qoladi, aks holda butunlay olib tashlanadi.
- Blokdan tashqaridagi teg majburiy: qiymatsiz so'rov bajarilmaydi.
- Qiymat matnga hech qachon qo'shilmaydi: teg bind parametrga aylanadi (ro'yxat: vergul bilan bir nechta
  parametr, shuning uchun `IN ({{teg}})` ko'rinishida yoziladi), keyin so'rov odatdagidek validator'dan o'tadi.
"""

import re
from dataclasses import dataclass, field
from typing import Any

import sqlalchemy as sa
from sqlalchemy.types import NullType
from sqlglot import exp

from app.datasources.models import SourceEngine
from app.query.validator import ValidatedQuery, not_allowed, validate_sql

TAG = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,39})\s*\}\}")
BLOCK = re.compile(r"\[\[(.*?)\]\]", re.DOTALL)
MAX_VALUES = 1000
_PREFIX = "__t_"
_MARK = "\x00"


class _TagParam(NullType):
    """Tursiz bind: bajarishda drayver "::VARCHAR" qo'shmaydi, baza turni ustundan oladi (sana = '2025-01-01').
    Literal ko'rinish faqat ko'rsatish va kesh kaliti uchun (literal_binds) ishlatiladi."""

    cache_ok = True

    def literal_processor(self, dialect: Any) -> Any:
        def process(value: Any) -> str:
            if isinstance(value, bool):
                return "TRUE" if value else "FALSE"
            if isinstance(value, int | float):
                return repr(value)
            return "'" + str(value).replace("'", "''") + "'"

        return process


def tags_of(sql: str) -> list[str]:
    """SQL'dagi teglar (takrorlanmas, uchragan tartibda)."""
    return list(dict.fromkeys(TAG.findall(sql or "")))


def sample_values(sql: str) -> dict[str, Any]:
    """Saqlashdagi tekshiruv uchun: har bir tegga sinov qiymati (so'rov bajarilmaydi)."""
    return {tag: "0" for tag in tags_of(sql)}


def has_template(sql: str) -> bool:
    return bool(TAG.search(sql or "")) or "[[" in (sql or "")


def _scalar(value: Any, tag: str) -> Any:
    if value is None or isinstance(value, dict | list):
        raise not_allowed(f"'{tag}' tegi qiymati noto'g'ri", tag=tag)
    return value


@dataclass
class Rendered:
    query: ValidatedQuery
    params: dict[str, Any] = field(default_factory=dict)

    def _with_markers(self, limit: int | None) -> str:
        query = ValidatedQuery(self.query.statement.copy(), self.query.dialect)
        for node in list(query.statement.find_all(exp.Placeholder)):
            node.replace(exp.Var(this=f"{_MARK}{node.name}{_MARK}"))
        return query.render(limit=limit)

    def _bind(self, rendered: str) -> str:
        # Foydalanuvchi matnidagi ikki nuqta parametr deb o'qilmasin, faqat bizning belgilar parametr bo'ladi
        escaped = rendered.replace(":", r"\:")
        return re.sub(f"{_MARK}([A-Za-z0-9_]+){_MARK}", r":\1", escaped)

    def text(self, limit: int | None = None) -> sa.TextClause:
        """Bajarish uchun: qiymatlar bind parametr sifatida."""
        return self._with_params(sa.text(self._bind(self._with_markers(limit))))

    def subquery_text(self) -> sa.TextClause:
        query = ValidatedQuery(self.query.statement.copy(), self.query.dialect)
        for node in list(query.statement.find_all(exp.Placeholder)):
            node.replace(exp.Var(this=f"{_MARK}{node.name}{_MARK}"))
        return self._with_params(sa.text("\n" + self._bind(query.render_subquery()) + "\n"))

    def _with_params(self, clause: sa.TextClause) -> sa.TextClause:
        binds = [sa.bindparam(name, value, type_=_TagParam()) for name, value in self.params.items()]
        return clause.bindparams(*binds) if binds else clause

    def display(self, limit: int | None = None) -> str:
        """Ko'rsatish, log va kesh kaliti uchun: qiymatlar literal ko'rinishida (bajarilmaydi)."""
        statement = self.query.statement.copy()
        for node in list(statement.find_all(exp.Placeholder)):
            node.replace(exp.convert(self.params[node.name]))
        return ValidatedQuery(statement, self.query.dialect).render(limit=limit)


def render(sql: str, engine: SourceEngine, values: dict[str, Any] | None = None) -> Rendered:
    """Teglarni parametrlarga aylantiradi va natijani validator'dan o'tkazadi."""
    values = {k: v for k, v in (values or {}).items() if v is not None and v != []}
    if _MARK in sql:
        raise not_allowed("SQL'da ruxsat etilmagan belgi bor")
    params: dict[str, Any] = {}

    def substitute(match: re.Match[str]) -> str:
        tag = match.group(1)
        if tag not in values:
            raise not_allowed(f"'{tag}' tegi uchun qiymat berilmagan", tag=tag)
        value = values[tag]
        if isinstance(value, list):
            if len(value) > MAX_VALUES:
                raise not_allowed(f"'{tag}' tegi uchun qiymatlar juda ko'p", tag=tag)
            names = []
            for index, item in enumerate(value):
                name = f"{_PREFIX}{tag}_{index}"
                params[name] = _scalar(item, tag)
                names.append(f":{name}")
            return ", ".join(names)
        name = f"{_PREFIX}{tag}"
        params[name] = _scalar(value, tag)
        return f":{name}"

    def block(match: re.Match[str]) -> str:
        inner = match.group(1)
        if "[[" in inner:
            raise not_allowed("Ichma-ich [[ ]] bloklar ruxsat etilmaydi")
        if not all(tag in values for tag in TAG.findall(inner)):
            return " "
        return inner

    text = BLOCK.sub(block, sql)
    if "[[" in text or "]]" in text:
        raise not_allowed("[[ ]] bloki yopilmagan")
    text = TAG.sub(substitute, text)
    query = validate_sql(text, engine)
    for node in query.statement.find_all(exp.Placeholder):
        if node.name not in params:
            raise not_allowed("SQL'da parametr belgilari (:nom, ?) ruxsat etilmaydi, {{teg}} ishlating")
    return Rendered(query=query, params=params)
