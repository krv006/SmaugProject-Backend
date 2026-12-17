"""Maydonlar katalogi (TZ v2): bir nechta jadvaldagi ustunlarni bitta mantiqiy maydonga birlashtiradi.

Masalan "Viloyat" = sales.region_code, branches.region_id. Dashboard filtri, cross-filter, drill va RLS
ustun nomi o'rniga shu maydonga tayanadi va har bir kartada uni o'z ustuniga aylantiradi.
"""

import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin


class FieldType(StrEnum):
    CATEGORY = "category"
    DATE = "date"
    NUMBER = "number"
    TEXT = "text"
    BOOLEAN = "boolean"


class SemanticField(IdMixin, TimestampMixin, Base):
    __tablename__ = "semantic_fields"
    __table_args__ = (UniqueConstraint("org_id", "name"),)

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[FieldType] = mapped_column(
        Enum(FieldType, name="semantic_field_type", values_callable=lambda e: [m.value for m in e]), nullable=False
    )
    description: Mapped[str | None] = mapped_column(Text)

    columns: Mapped[list["SemanticFieldColumn"]] = relationship(
        back_populates="field", cascade="all, delete-orphan", lazy="selectin"
    )


class SemanticFieldColumn(IdMixin, Base):
    """Maydonning bitta jadvaldagi ustuni. Jadval yoki ustun o'chirilsa, bog'lanish ham o'chadi."""

    __tablename__ = "semantic_field_columns"
    __table_args__ = (UniqueConstraint("field_id", "column_id"),)

    field_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("semantic_fields.id", ondelete="CASCADE"), index=True, nullable=False
    )
    column_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("db_columns.id", ondelete="CASCADE"), index=True, nullable=False
    )

    field: Mapped[SemanticField] = relationship(back_populates="columns")
