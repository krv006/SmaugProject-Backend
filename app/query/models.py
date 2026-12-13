import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin, utcnow


class QueryMode(StrEnum):
    BUILDER = "builder"
    SQL = "sql"


class ExecutionStatus(StrEnum):
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


def query_mode_column() -> Enum:
    return Enum(QueryMode, name="query_mode", values_callable=lambda e: [m.value for m in e])


class QueryExecution(IdMixin, TimestampMixin, Base):
    """So'rovlar logi va tarixi: kim, qachon, qaysi manba, davomiyligi, qatorlar soni, xato."""

    __tablename__ = "query_executions"

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    data_source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("data_sources.id", ondelete="SET NULL"))
    question_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("questions.id", ondelete="SET NULL"))
    mode: Mapped[QueryMode] = mapped_column(query_mode_column(), nullable=False)
    # Foydalanuvchi manba ruxsatisiz (kolleksiya orqali) bajargan bo'lsa, matn saqlanmaydi
    sql_text: Mapped[str | None] = mapped_column(Text)
    query_spec: Mapped[dict | None] = mapped_column(JSONType)
    sql_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[ExecutionStatus] = mapped_column(
        Enum(ExecutionStatus, name="execution_status", values_callable=lambda e: [m.value for m in e]),
        default=ExecutionStatus.RUNNING,
        nullable=False,
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    row_count: Mapped[int | None] = mapped_column(BigInteger)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
