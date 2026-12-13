"""Vizual query builder holati (query_spec): JSON sifatida saqlanadi va SQL'ga kompilyatsiya qilinadi."""

import uuid
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FilterOp(StrEnum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    BETWEEN = "between"
    IN = "in"
    CONTAINS = "contains"
    STARTS_WITH = "starts_with"
    IS_NULL = "is_null"
    NOT_NULL = "not_null"
    LAST_DAYS = "last_days"
    LAST_MONTHS = "last_months"
    THIS_MONTH = "this_month"
    THIS_YEAR = "this_year"


class AggFunc(StrEnum):
    COUNT = "count"
    COUNT_DISTINCT = "count_distinct"
    SUM = "sum"
    AVG = "avg"
    MIN = "min"
    MAX = "max"
    MEDIAN = "median"


DateStep = Literal["day", "week", "month", "quarter", "year"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpecSource(_Strict):
    """Jadval (yoki yuklangan fayl) yoki saqlangan savol: aynan bittasi."""

    table_id: uuid.UUID | None = None
    question_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "SpecSource":
        if (self.table_id is None) == (self.question_id is None):
            raise ValueError("table_id yoki question_id dan aynan bittasi berilishi kerak")
        return self


class Condition(_Strict):
    column: str = Field(min_length=1, max_length=255)
    op: FilterOp
    value: Any = None


class OrGroup(_Strict):
    """Bir darajali OR guruhi."""

    any_of: list[Condition] = Field(min_length=1, max_length=20)


class Aggregation(_Strict):
    func: AggFunc
    column: str | None = Field(None, max_length=255, description="count uchun bo'sh bo'lishi mumkin")

    @model_validator(mode="after")
    def _column_required(self) -> "Aggregation":
        if self.column is None and self.func != AggFunc.COUNT:
            raise ValueError(f"{self.func.value} uchun ustun kerak")
        return self


class GroupBy(_Strict):
    column: str = Field(min_length=1, max_length=255)
    step: DateStep | None = Field(None, description="Faqat sana ustunlari uchun")


class OrderBy(_Strict):
    by: str = Field(min_length=1, max_length=255, description="Natijadagi ustun nomi")
    direction: Literal["asc", "desc"] = "asc"


class QuerySpec(_Strict):
    source: SpecSource
    columns: list[str] | None = Field(None, max_length=200, description="Agregatsiyasiz so'rovda ko'rsatiladigan")
    filters: list[Condition | OrGroup] = Field(default_factory=list, max_length=20, description="AND bilan")
    aggregations: list[Aggregation] = Field(default_factory=list, max_length=10)
    group_by: list[GroupBy] = Field(default_factory=list, max_length=2)
    order_by: list[OrderBy] = Field(default_factory=list, max_length=5)
    limit: int | None = Field(None, ge=1, le=10_000)

    @model_validator(mode="after")
    def _columns_only_without_aggregation(self) -> "QuerySpec":
        if self.columns is not None and (self.aggregations or self.group_by):
            raise ValueError("columns agregatsiya yoki guruhlash bilan birga berilmaydi")
        return self
