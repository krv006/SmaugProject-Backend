import uuid
from enum import StrEnum

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class CollectionLevel(StrEnum):
    VIEW = "view"
    EDIT = "edit"


class Collection(IdMixin, TimestampMixin, Base):
    """Papka: so'rovlar va dashboardlar shu yerda saqlanadi."""

    __tablename__ = "collections"
    __table_args__ = (
        # Foydalanuvchida bitta shaxsiy (ildiz) kolleksiya
        Index(
            "uq_collections_personal_owner",
            "owner_id",
            unique=True,
            postgresql_where=text("is_personal"),
            sqlite_where=text("is_personal"),
        ),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("collections.id", ondelete="CASCADE"), index=True
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="SET NULL"))
    # Har bir foydalanuvchida bitta shaxsiy kolleksiya bor
    is_personal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class CollectionPermission(IdMixin, TimestampMixin, Base):
    __tablename__ = "collection_permissions"
    __table_args__ = (UniqueConstraint("collection_id", "group_id"),)

    collection_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("collections.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    level: Mapped[CollectionLevel] = mapped_column(
        Enum(CollectionLevel, name="collection_level", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
