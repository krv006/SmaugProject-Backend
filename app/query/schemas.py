import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.datasources.models import SemanticType
from app.query.models import ExecutionStatus, QueryMode
from app.query.spec import QuerySpec
from app.query.validator import MAX_SQL_LENGTH


class QueryBody(BaseModel):
    """SQL yoki builder so'rovi: mode'ga mos maydon berilishi shart."""

    mode: QueryMode
    sql: str | None = Field(None, max_length=MAX_SQL_LENGTH)
    query_spec: QuerySpec | None = None

    @model_validator(mode="after")
    def _matching_field(self) -> "QueryBody":
        if self.mode == QueryMode.SQL and (not self.sql or self.query_spec):
            raise ValueError("mode=sql uchun faqat sql beriladi")
        if self.mode == QueryMode.BUILDER and (self.query_spec is None or self.sql):
            raise ValueError("mode=builder uchun faqat query_spec beriladi")
        return self


TagScalar = str | int | float | bool
TagValue = TagScalar | list[TagScalar]


class RunRequest(QueryBody):
    data_source_id: uuid.UUID
    parameters: dict[str, TagValue] = Field(
        default_factory=dict,
        max_length=50,
        description="SQL'dagi {{teg}} qiymatlari (muharrirda sinash uchun). Berilmagan teg bilan [[ ]] bloki tushadi",
    )
    execution_id: uuid.UUID | None = Field(
        None, description="Frontend yaratadi: javob kelmasidan oldin so'rovni to'xtatish uchun"
    )
    use_cache: bool = True


class CompileRequest(BaseModel):
    data_source_id: uuid.UUID
    query_spec: QuerySpec


class CompileOut(BaseModel):
    sql: str


class ResultColumn(BaseModel):
    name: str
    type: SemanticType


class RunOut(BaseModel):
    execution_id: uuid.UUID
    columns: list[ResultColumn]
    rows: list[list[Any]]
    row_count: int
    truncated: bool = Field(description="true: natija manbaning max_rows limitida kesildi")
    duration_ms: int
    cached: bool
    sql: str | None = Field(description="Bajarilgan SQL; manbaga ruxsati yo'qlarga null")
    suggested_viz: str


class CancelOut(BaseModel):
    execution_id: uuid.UUID
    status: str = "cancel_requested"


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    data_source_id: uuid.UUID | None
    question_id: uuid.UUID | None
    mode: QueryMode
    sql_text: str | None
    query_spec: dict[str, Any] | None
    status: ExecutionStatus
    duration_ms: int | None
    row_count: int | None
    error: str | None
    started_at: datetime
