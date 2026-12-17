import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.datasources.models import SemanticType
from app.fields.models import FieldType

MAX_COLUMNS = 200


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldCreate(_Strict):
    name: str = Field(min_length=1, max_length=100)
    type: FieldType
    description: str | None = Field(None, max_length=2000)
    column_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_COLUMNS)


class FieldUpdate(_Strict):
    """Faqat berilgan maydonlar o'zgaradi. column_ids berilsa, ro'yxat to'liq almashtiriladi."""

    name: str | None = Field(None, min_length=1, max_length=100)
    type: FieldType | None = None
    description: str | None = Field(None, max_length=2000)
    column_ids: list[uuid.UUID] | None = Field(None, max_length=MAX_COLUMNS)


class FieldColumnOut(BaseModel):
    column_id: uuid.UUID
    column: str
    semantic_type: SemanticType
    table_id: uuid.UUID
    table: str
    schema_name: str
    data_source_id: uuid.UUID
    is_active: bool = Field(description="false: ustun yoki jadval manbada o'chirilgan")


class FieldOut(BaseModel):
    id: uuid.UUID
    name: str
    type: FieldType
    description: str | None
    columns: list[FieldColumnOut]
    created_at: datetime
    updated_at: datetime
