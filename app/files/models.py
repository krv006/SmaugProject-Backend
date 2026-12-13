import uuid
from enum import StrEnum

from sqlalchemy import BigInteger, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin


class FileType(StrEnum):
    CSV = "csv"
    TSV = "tsv"
    XLSX = "xlsx"
    XLS = "xls"


class FileStatus(StrEnum):
    UPLOADED = "uploaded"  # yuklandi, import kutilmoqda
    IMPORTING = "importing"
    READY = "ready"
    FAILED = "failed"


class UploadedFile(IdMixin, TimestampMixin, Base):
    """Yuklangan fayl va undan yaratilgan DuckDB jadvali (bitta varaq = bitta yozuv)."""

    __tablename__ = "uploaded_files"

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    data_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="CASCADE"), index=True
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("db_tables.id", ondelete="SET NULL"))
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # storage/uploads/{id}/ ichidagi asl fayl (STORAGE_DIR ga nisbatan)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_type: Mapped[FileType] = mapped_column(
        Enum(FileType, name="file_type", values_callable=lambda e: [m.value for m in e]), nullable=False
    )
    sheet: Mapped[str | None] = mapped_column(String(255))
    table_name: Mapped[str | None] = mapped_column(String(255))
    import_options: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    status: Mapped[FileStatus] = mapped_column(
        Enum(FileStatus, name="file_status", values_callable=lambda e: [m.value for m in e]),
        default=FileStatus.UPLOADED,
        nullable=False,
    )
    row_count: Mapped[int | None] = mapped_column(BigInteger)
    warnings: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
