"""Kolleksiya ruxsatlari.

- Admin: hamma umumiy kolleksiyalarda edit. Boshqalarning shaxsiy kolleksiyalarini ham ochadi (ro'yxatda yo'q).
- Shaxsiy kolleksiya (va uning ichidagilar): faqat egasi va Admin, edit.
- Umumiy kolleksiya: foydalanuvchi guruhlariga shu kolleksiyada berilgan eng yuqori daraja (view / edit).
  Ichki kolleksiya yaratilganda ota kolleksiya ruxsatlari nusxalanadi, keyin alohida boshqariladi.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.collections.models import Collection, CollectionLevel, CollectionPermission
from app.core.errors import forbidden, not_found
from app.users.models import GroupMember, Role, User

MAX_DEPTH = 10


@dataclass(frozen=True)
class _Node:
    parent_id: uuid.UUID | None
    is_personal: bool
    owner_id: uuid.UUID | None


class CollectionAccess:
    """Bitta so'rov davomida kolleksiya darajalarini hisoblaydi (ro'yxatlarda N+1 so'rov bo'lmasin)."""

    def __init__(self, db: Session, user: User) -> None:
        self.db = db
        self.user = user
        self._nodes: dict[uuid.UUID, _Node] | None = None
        self._groups: dict[uuid.UUID, CollectionLevel] | None = None

    @property
    def nodes(self) -> dict[uuid.UUID, _Node]:
        if self._nodes is None:
            rows = self.db.execute(
                select(Collection.id, Collection.parent_id, Collection.is_personal, Collection.owner_id).where(
                    Collection.org_id == self.user.org_id
                )
            )
            self._nodes = {r.id: _Node(r.parent_id, r.is_personal, r.owner_id) for r in rows}
        return self._nodes

    @property
    def group_levels(self) -> dict[uuid.UUID, CollectionLevel]:
        if self._groups is None:
            levels: dict[uuid.UUID, CollectionLevel] = {}
            rows = self.db.execute(
                select(CollectionPermission.collection_id, CollectionPermission.level)
                .join(GroupMember, GroupMember.group_id == CollectionPermission.group_id)
                .where(GroupMember.user_id == self.user.id)
            )
            for collection_id, level in rows:
                if levels.get(collection_id) != CollectionLevel.EDIT:
                    levels[collection_id] = level
            self._groups = levels
        return self._groups

    def root(self, collection_id: uuid.UUID) -> _Node | None:
        node = self.nodes.get(collection_id)
        seen: set[uuid.UUID] = {collection_id}
        while node is not None and node.parent_id is not None and node.parent_id not in seen:
            seen.add(node.parent_id)
            parent = self.nodes.get(node.parent_id)
            if parent is None:
                break
            node = parent
        return node

    def is_personal(self, collection_id: uuid.UUID) -> bool:
        root = self.root(collection_id)
        return root is not None and root.is_personal

    def level(self, collection_id: uuid.UUID | None) -> CollectionLevel | None:
        if collection_id is None or collection_id not in self.nodes:
            return None
        root = self.root(collection_id)
        if root is not None and root.is_personal:
            mine = root.owner_id == self.user.id
            return CollectionLevel.EDIT if mine or self.user.role == Role.ADMIN else None
        if self.user.role == Role.ADMIN:
            return CollectionLevel.EDIT
        return self.group_levels.get(collection_id)

    def can_view(self, collection_id: uuid.UUID | None) -> bool:
        return self.level(collection_id) is not None

    def can_edit(self, collection_id: uuid.UUID | None) -> bool:
        return self.user.role != Role.VIEWER and self.level(collection_id) == CollectionLevel.EDIT

    def depth(self, collection_id: uuid.UUID) -> int:
        depth, current = 1, self.nodes.get(collection_id)
        while current is not None and current.parent_id is not None and depth <= MAX_DEPTH:
            depth += 1
            current = self.nodes.get(current.parent_id)
        return depth

    def is_descendant(self, collection_id: uuid.UUID, ancestor_id: uuid.UUID) -> bool:
        current: uuid.UUID | None = collection_id
        for _ in range(MAX_DEPTH + 1):
            if current is None:
                return False
            if current == ancestor_id:
                return True
            node = self.nodes.get(current)
            current = node.parent_id if node else None
        return False


def get_collection(db: Session, user: User, collection_id: uuid.UUID, access: CollectionAccess) -> Collection:
    """Ko'rish ruxsati bo'lmasa ham 404."""
    collection = db.get(Collection, collection_id)
    if collection is None or collection.org_id != user.org_id or not access.can_view(collection.id):
        raise not_found("Kolleksiya")
    return collection


def require_edit(db: Session, user: User, collection_id: uuid.UUID, access: CollectionAccess | None = None) -> None:
    access = access or CollectionAccess(db, user)
    get_collection(db, user, collection_id, access)
    if not access.can_edit(collection_id):
        raise forbidden("Bu kolleksiyaga yozish ruxsati yo'q")


def personal_collection(db: Session, user: User) -> Collection:
    """Foydalanuvchining shaxsiy kolleksiyasi (odatda foydalanuvchi yaratilganda paydo bo'ladi, users/service.py);
    yo'q bo'lsa yaratadi (commit chaqiruvchida)."""
    query = select(Collection).where(Collection.owner_id == user.id, Collection.is_personal.is_(True))
    found = db.scalars(query).first()
    if found is not None:
        return found
    collection = Collection(org_id=user.org_id, name=user.full_name, owner_id=user.id, is_personal=True)
    try:
        with db.begin_nested():
            db.add(collection)
    except IntegrityError:  # parallel so'rov allaqachon yaratgan
        found = db.scalars(query).first()
        assert found is not None
        return found
    return collection
