"""Saqlangan so'rovlarga ruxsat.

Ko'rish (natijani olish): Admin; savol turgan kolleksiyaga view/edit ruxsati bor guruh a'zosi; yoki egasi,
agar manbaga kirishi hali ham saqlangan bo'lsa. Tahrirlash: Admin, egasi (manba ruxsati bilan) yoki
kolleksiyaga edit ruxsati bor Analyst.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collections.models import CollectionLevel, CollectionPermission
from app.core.errors import not_found
from app.datasources.models import ACCESS_RANK, AccessLevel, DataSource
from app.datasources.service import access_level
from app.query.models import QueryMode
from app.questions.models import Question
from app.users.models import GroupMember, Role, User


def required_level(mode: QueryMode) -> AccessLevel:
    return AccessLevel.SQL if mode == QueryMode.SQL else AccessLevel.QUERY_BUILDER


def source_of(db: Session, question: Question) -> DataSource | None:
    if question.data_source_id is None:
        return None
    ds = db.get(DataSource, question.data_source_id)
    return ds if ds is not None and ds.org_id == question.org_id else None


def has_source_access(db: Session, user: User, ds: DataSource | None, mode: QueryMode) -> bool:
    return ds is not None and ACCESS_RANK[access_level(db, user, ds)] >= ACCESS_RANK[required_level(mode)]


def collection_levels(db: Session, user: User, collection_id: uuid.UUID | None) -> set[CollectionLevel]:
    if collection_id is None:
        return set()
    return set(
        db.scalars(
            select(CollectionPermission.level)
            .join(GroupMember, GroupMember.group_id == CollectionPermission.group_id)
            .where(CollectionPermission.collection_id == collection_id, GroupMember.user_id == user.id)
        )
    )


def can_view(db: Session, user: User, question: Question) -> bool:
    if user.role == Role.ADMIN:
        return True
    if collection_levels(db, user, question.collection_id):
        return True
    return question.created_by == user.id and has_source_access(db, user, source_of(db, question), question.mode)


def can_edit(db: Session, user: User, question: Question) -> bool:
    if user.role == Role.ADMIN:
        return True
    if user.role != Role.ANALYST:
        return False
    if CollectionLevel.EDIT in collection_levels(db, user, question.collection_id):
        return True
    return question.created_by == user.id and has_source_access(db, user, source_of(db, question), question.mode)


def get_question(db: Session, user: User, question_id: uuid.UUID) -> Question:
    """Ko'rish ruxsati bo'lmasa ham 404: boshqaning savoli borligi oshkor qilinmaydi."""
    question = db.get(Question, question_id)
    if question is None or question.org_id != user.org_id or not can_view(db, user, question):
        raise not_found("Savol")
    return question
