import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, JSONType, TimestampMixin


class CardType(StrEnum):
    VIZ = "viz"
    TEXT = "text"


class Dashboard(IdMixin, TimestampMixin, Base):
    __tablename__ = "dashboards"

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    # Bo'sh bo'lmagan kolleksiyani API o'chirmaydi
    collection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("collections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # [{"id", "name", "type": date|category|number, "default": {"op", "value"} | null}]
    filters: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    # Avto-yangilanish, daqiqa; 0: o'chirilgan
    refresh_interval: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))

    cards: Mapped[list["DashboardCard"]] = relationship(
        back_populates="dashboard",
        cascade="all, delete-orphan",
        order_by="DashboardCard.position",
    )


class DashboardCard(IdMixin, TimestampMixin, Base):
    __tablename__ = "dashboard_cards"

    dashboard_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dashboards.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Savol o'chirilsa karta "savol o'chirilgan" holatida qoladi
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("questions.id", ondelete="SET NULL"), index=True
    )
    card_type: Mapped[CardType] = mapped_column(
        Enum(CardType, name="card_type", values_callable=lambda e: [m.value for m in e]), nullable=False
    )
    text: Mapped[str | None] = mapped_column(Text)
    # {"x", "y", "w", "h"}: 12 ustunli grid
    layout: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    # {filter_id: ustun nomi}
    filter_mappings: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    # So'rovda kelgan tartib (frontend ro'yxati uchun)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    dashboard: Mapped[Dashboard] = relationship(back_populates="cards")
