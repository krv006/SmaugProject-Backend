import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.datasources.models import AccessLevel, SemanticType, SourceEngine, SyncStatus, TableType

SqlEngine = Literal["postgres", "mysql", "mssql"]
SslMode = Literal["disabled", "require", "verify"]


class DataSourceOptions(BaseModel):
    ssl_mode: SslMode = Field("disabled", description="disabled / require (sertifikat tekshirilmaydi) / verify")
    timeout_seconds: int = Field(60, ge=1, le=300, description="So'rov timeout'i, soniya")
    max_rows: int = Field(10_000, ge=1, le=1_000_000, description="Natijadagi maksimal qatorlar")
    pool_size: int = Field(5, ge=1, le=20)
    schemas: list[str] | None = Field(None, description="Faqat shu sxemalar sinxronlanadi; bo'sh bo'lsa hammasi")


class ConnectionFields(BaseModel):
    engine: SqlEngine
    host: str = Field(min_length=1, max_length=255)
    port: int | None = Field(None, ge=1, le=65535, description="Bo'sh bo'lsa standart port")
    database: str = Field(min_length=1, max_length=255)
    username: str = Field(min_length=1, max_length=255)
    password: str | None = Field(None, max_length=1024)
    options: DataSourceOptions = Field(default_factory=DataSourceOptions)


class DataSourceCreate(ConnectionFields):
    name: str = Field(min_length=1, max_length=200)


class DataSourceTest(ConnectionFields):
    data_source_id: uuid.UUID | None = Field(
        None, description="Mavjud manbani tekshirishda: parol berilmasa, saqlangan parol ishlatiladi"
    )


class DataSourceUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    host: str | None = Field(None, min_length=1, max_length=255)
    port: int | None = Field(None, ge=1, le=65535)
    database: str | None = Field(None, min_length=1, max_length=255)
    username: str | None = Field(None, min_length=1, max_length=255)
    password: str | None = Field(None, max_length=1024, description="Berilmasa, eski parol qoladi")
    options: DataSourceOptions | None = None


class ConnectionCheckOut(BaseModel):
    ok: bool
    server_version: str | None = None
    read_only: bool
    write_privileges: list[str] = []
    warning: str | None = None
    readonly_sql: str | None = Field(None, description="Read-only foydalanuvchi yaratish uchun tayyor SQL")


class DataSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    engine: SourceEngine
    host: str | None
    port: int | None
    database: str | None
    username: str | None
    has_password: bool
    options: dict[str, Any]
    sync_status: SyncStatus
    sync_error: str | None
    last_synced_at: datetime | None
    last_scanned_at: datetime | None
    created_at: datetime
    updated_at: datetime
    access_level: AccessLevel


class DataSourceSaved(DataSourceOut):
    check: ConnectionCheckOut | None = None
    sync_job_id: uuid.UUID | None = None


class JobAccepted(BaseModel):
    job_id: uuid.UUID
    status: str


class PermissionItem(BaseModel):
    group_id: uuid.UUID
    level: AccessLevel


class PermissionsUpdate(BaseModel):
    permissions: list[PermissionItem]


class PermissionOut(BaseModel):
    group_id: uuid.UUID
    group_name: str
    level: AccessLevel


class ColumnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    db_type: str
    semantic_type: SemanticType
    is_pk: bool
    fk_column_id: uuid.UUID | None
    position: int
    stats: dict[str, Any]


class TableOut(BaseModel):
    id: uuid.UUID
    schema_name: str
    name: str
    type: TableType
    row_estimate: int | None
    columns: list[ColumnOut]


class SchemaOut(BaseModel):
    name: str
    tables: list[TableOut]


class SchemaTreeOut(BaseModel):
    data_source_id: uuid.UUID
    sync_status: SyncStatus
    last_synced_at: datetime | None
    schemas: list[SchemaOut]


class TablePreviewOut(BaseModel):
    table_id: uuid.UUID
    columns: list[ColumnOut]
    rows: list[list[Any]]


class ColumnValuesOut(BaseModel):
    column_id: uuid.UUID
    values: list[Any] | None = Field(description="null: qiymatlar keshlanmagan (1000 dan ko'p yoki skanerlanmagan)")
