import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.files.models import FileStatus, FileType
from app.files.parse import DATE_FORMATS, ColumnType, snake_case

DateFormat = Literal["DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"]
assert set(DATE_FORMATS) == {"DD.MM.YYYY", "YYYY-MM-DD", "MM/DD/YYYY"}


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_name: str
    size_bytes: int
    file_type: FileType
    sheet: str | None
    table_name: str | None
    table_id: uuid.UUID | None
    status: FileStatus
    row_count: int | None
    warnings: list[dict[str, Any]]
    error: str | None
    import_options: dict[str, Any]
    uploaded_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class InspectColumn(BaseModel):
    index: int = Field(description="Fayldagi ustun tartib raqami (0 dan)")
    source_name: str = Field(description="Fayldagi sarlavha")
    name: str = Field(description="Tozalangan (snake_case) nom")
    type: ColumnType
    date_format: str | None


class InspectOut(BaseModel):
    file_id: uuid.UUID
    file_type: FileType
    sheets: list[str] | None
    sheet: str | None
    encoding: str | None
    delimiter: str | None
    header_row: int
    skip_rows: int
    columns: list[InspectColumn]
    rows: list[list[Any]] = Field(description="Birinchi 100 qator")


class ImportColumn(BaseModel):
    index: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=63)
    type: ColumnType
    date_format: DateFormat | None = None
    skip: bool = Field(False, description="Ustunni import qilmaslik")

    @field_validator("name")
    @classmethod
    def _clean(cls, value: str) -> str:
        cleaned = snake_case(value)
        if not cleaned:
            raise ValueError("Ustun nomi bo'sh bo'lmasligi kerak")
        return cleaned


class SheetImport(BaseModel):
    sheet: str | None = Field(None, description="Excel varag'i; CSV uchun bo'sh")
    table_name: str | None = Field(None, max_length=63, description="Bo'sh bo'lsa fayl nomidan olinadi")
    header_row: int = Field(1, ge=0, le=1000, description="Sarlavha qatori (1 dan); 0 - sarlavha yo'q")
    skip_rows: int = Field(0, ge=0, le=100_000, description="Sarlavhadan keyin tashlanadigan qatorlar")
    columns: list[ImportColumn] | None = Field(None, description="Bo'sh bo'lsa aniqlangan turlar ishlatiladi")


class ImportRequest(BaseModel):
    sheets: list[SheetImport] = Field(min_length=1, max_length=50)
    delimiter: Literal[",", ";", "\t", "|"] | None = None
    encoding: str | None = Field(None, max_length=40)


class ImportJob(BaseModel):
    file_id: uuid.UUID
    job_id: uuid.UUID
    table_name: str


class ImportAccepted(BaseModel):
    jobs: list[ImportJob]
