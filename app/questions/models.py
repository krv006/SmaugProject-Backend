import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, JSONType, TimestampMixin
from app.query.models import QueryMode, query_mode_column


class VizType(StrEnum):
    TABLE = "table"
    KPI = "kpi"
    BAR = "bar"
    STACKED_BAR = "stacked_bar"
    LINE = "line"
    AREA = "area"
    PIE = "pie"
    PIVOT = "pivot"


class Question(IdMixin, TimestampMixin, Base):
    """Saqlangan so'rov va uning vizualizatsiyasi."""

    __tablename__ = "questions"

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    collection_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("collections.id", ondelete="SET NULL"), index=True
    )
    # Manba o'chirilsa savol qoladi ("manba topilmadi" holati)
    data_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="SET NULL"), index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    mode: Mapped[QueryMode] = mapped_column(query_mode_column(), nullable=False)
    query_spec: Mapped[dict | None] = mapped_column(JSONType)
    sql_text: Mapped[str | None] = mapped_column(Text)
    viz_type: Mapped[VizType] = mapped_column(
        Enum(VizType, name="viz_type", values_callable=lambda e: [m.value for m in e]),
        default=VizType.TABLE,
        nullable=False,
    )
    viz_settings: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    # Natija kesh muddati, soniya. null: standart, 0: keshlanmaydi
    cache_ttl: Mapped[int | None] = mapped_column(Integer)
    # [{"name", "type"}]: savol boshqa so'rovga manba bo'lganda ishlatiladi
    result_columns: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
