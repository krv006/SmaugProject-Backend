"""Saqlangan so'rovlarga ruxsat.

Ko'rish (natijani olish): Admin; savol turgan kolleksiyani ko'ra oladigan foydalanuvchi (guruh ruxsati yoki
shaxsiy kolleksiya egasi); yoki egasi,
agar manbaga kirishi hali ham saqlangan bo'lsa. Tahrirlash: Admin, egasi (manba ruxsati bilan) yoki
kolleksiyaga edit ruxsati bor Analyst.
"""

import uuid

from sqlalchemy.orm import Session

from app.collections.service import CollectionAccess
from app.core.errors import not_found
from app.datasources.models import ACCESS_RANK, AccessLevel, DataSource
from app.datasources.service import access_level
from app.query.models import QueryMode
from app.questions.models import Question
from app.users.models import Role, User


def required_level(mode: QueryMode) -> AccessLevel:
    return AccessLevel.SQL if mode == QueryMode.SQL else AccessLevel.QUERY_BUILDER


def source_of(db: Session, question: Question) -> DataSource | None:
    if question.data_source_id is None:
        return None
    ds = db.get(DataSource, question.data_source_id)
    return ds if ds is not None and ds.org_id == question.org_id else None


def has_source_access(db: Session, user: User, ds: DataSource | None, mode: QueryMode) -> bool:
    return ds is not None and ACCESS_RANK[access_level(db, user, ds)] >= ACCESS_RANK[required_level(mode)]


def can_view(db: Session, user: User, question: Question, access: CollectionAccess | None = None) -> bool:
    if user.role == Role.ADMIN:
        return True
    if (access or CollectionAccess(db, user)).can_view(question.collection_id):
        return True
    return question.created_by == user.id and has_source_access(db, user, source_of(db, question), question.mode)


def can_edit(db: Session, user: User, question: Question, access: CollectionAccess | None = None) -> bool:
    if user.role == Role.ADMIN:
        return True
    if user.role != Role.ANALYST:
        return False
    if (access or CollectionAccess(db, user)).can_edit(question.collection_id):
        return True
    return question.created_by == user.id and has_source_access(db, user, source_of(db, question), question.mode)


def get_question(db: Session, user: User, question_id: uuid.UUID) -> Question:
    """Ko'rish ruxsati bo'lmasa ham 404: boshqaning savoli borligi oshkor qilinmaydi."""
    question = db.get(Question, question_id)
    if question is None or question.org_id != user.org_id or not can_view(db, user, question):
        raise not_found("Savol")
    return question
