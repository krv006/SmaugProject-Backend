"""Alembic autogenerate uchun barcha modellarni bitta joyda import qilish."""

from app.audit.models import AuditLog
from app.collections.models import Collection, CollectionPermission
from app.db.base import Base
from app.users.models import Group, GroupMember, Organization, User

__all__ = [
    "AuditLog",
    "Base",
    "Collection",
    "CollectionPermission",
    "Group",
    "GroupMember",
    "Organization",
    "User",
]
