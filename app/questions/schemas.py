import json
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, Field

from app.query.models import QueryMode
from app.query.schemas import QueryBody, ResultColumn
from app.query.spec import QuerySpec
from app.query.validator import MAX_SQL_LENGTH
from app.questions.models import VizType

_MAX_SETTINGS_BYTES = 20_000


def _small(value: dict[str, Any]) -> dict[str, Any]:
    if len(json.dumps(value)) > _MAX_SETTINGS_BYTES:
        raise ValueError("viz_settings juda katta")
    return value


VizSettings = Annotated[dict[str, Any], AfterValidator(_small)]
CacheTtl = Annotated[int | None, Field(ge=0, le=86_400, description="Soniya; null: standart, 0: keshlanmaydi")]


class QuestionCreate(QueryBody):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    data_source_id: uuid.UUID
    collection_id: uuid.UUID | None = None
    viz_type: VizType = VizType.TABLE
    viz_settings: VizSettings = Field(default_factory=dict)
    cache_ttl: CacheTtl = None


class QuestionUpdate(BaseModel):
    """Faqat berilgan maydonlar o'zgaradi. So'rovni o'zgartirishda mode + sql yoki query_spec."""

    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    collection_id: uuid.UUID | None = None
    mode: QueryMode | None = None
    sql: str | None = Field(None, max_length=MAX_SQL_LENGTH)
    query_spec: QuerySpec | None = None
    viz_type: VizType | None = None
    viz_settings: VizSettings | None = None
    cache_ttl: CacheTtl = None


class QuestionOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    collection_id: uuid.UUID | None
    data_source_id: uuid.UUID | None = Field(description="null: manba o'chirilgan")
    mode: QueryMode
    sql: str | None = Field(description="Manbaga ruxsati yo'qlarga null")
    query_spec: dict[str, Any] | None = Field(description="Manbaga ruxsati yo'qlarga null")
    viz_type: VizType
    viz_settings: dict[str, Any]
    cache_ttl: int | None
    result_columns: list[ResultColumn]
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    can_edit: bool


class ResultsRequest(BaseModel):
    execution_id: uuid.UUID | None = None
    use_cache: bool = True
