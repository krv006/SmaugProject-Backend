import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, JSONType, TimestampMixin


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class SourceEngine(StrEnum):
    POSTGRES = "postgres"
    MYSQL = "mysql"
    MSSQL = "mssql"
    FILES = "files"  # ichki "Yuklangan fayllar" manbasi (DuckDB)


class SyncStatus(StrEnum):
    NEVER = "never"
    RUNNING = "running"
    OK = "ok"
    FAILED = "failed"


class AccessLevel(StrEnum):
    NONE = "none"
    QUERY_BUILDER = "query_builder"
    SQL = "sql"


ACCESS_RANK = {AccessLevel.NONE: 0, AccessLevel.QUERY_BUILDER: 1, AccessLevel.SQL: 2}


class TableType(StrEnum):
    TABLE = "table"
    VIEW = "view"


class SemanticType(StrEnum):
    NUMBER = "number"
    STRING = "string"
    DATE = "date"
    DATETIME = "datetime"
    BOOLEAN = "boolean"
    CATEGORY = "category"
    ID = "id"
    OTHER = "other"  # JSON, binar va boshqalar: skanerlanmaydi


class DataSource(IdMixin, TimestampMixin, Base):
    __tablename__ = "data_sources"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    engine: Mapped[SourceEngine] = mapped_column(_enum(SourceEngine, "source_engine"), nullable=False)
    host: Mapped[str | None] = mapped_column(String(255))
    port: Mapped[int | None] = mapped_column(Integer)
    database: Mapped[str | None] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(255))
    # AES-256-GCM bilan shifrlangan JSON: {"password": ...}. API javobida hech qachon qaytmaydi.
    secret_encrypted: Mapped[str | None] = mapped_column(Text)
    # ssl_mode, timeout_seconds, max_rows, pool_size, schemas
    options: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    sync_status: Mapped[SyncStatus] = mapped_column(
        _enum(SyncStatus, "sync_status"), default=SyncStatus.NEVER, nullable=False
    )
    sync_error: Mapped[str | None] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))

    @property
    def is_files(self) -> bool:
        return self.engine == SourceEngine.FILES


class DataSourcePermission(IdMixin, TimestampMixin, Base):
    __tablename__ = "datasource_permissions"
    __table_args__ = (UniqueConstraint("data_source_id", "group_id"),)

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    level: Mapped[AccessLevel] = mapped_column(_enum(AccessLevel, "access_level"), nullable=False)


class DbTable(IdMixin, TimestampMixin, Base):
    """Sinxronlangan jadval yoki view. O'chirilgan jadval is_active=false bo'ladi."""

    __tablename__ = "db_tables"
    __table_args__ = (UniqueConstraint("data_source_id", "schema", "name"),)

    data_source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="CASCADE"), index=True
    )
    schema: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[TableType] = mapped_column(_enum(TableType, "table_type"), nullable=False)
    row_estimate: Mapped[int | None] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    columns: Mapped[list["DbColumn"]] = relationship(
        back_populates="table", order_by="DbColumn.position", cascade="all, delete-orphan", passive_deletes=True
    )


class DbColumn(IdMixin, TimestampMixin, Base):
    __tablename__ = "db_columns"
    __table_args__ = (UniqueConstraint("table_id", "name"),)

    table_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("db_tables.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    db_type: Mapped[str] = mapped_column(String(255), nullable=False)
    semantic_type: Mapped[SemanticType] = mapped_column(_enum(SemanticType, "semantic_type"), nullable=False)
    is_pk: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fk_column_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("db_columns.id", ondelete="SET NULL"))
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # row_count, null_count, null_percent, distinct_count, min, max
    stats: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    # Filtr dropdown'lari uchun birinchi 1000 ta noyob qiymat (kuniga bir marta)
    cached_values: Mapped[list | None] = mapped_column(JSONType)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    table: Mapped[DbTable] = relationship(back_populates="columns")
