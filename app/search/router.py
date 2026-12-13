import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.auth.deps import CurrentUser, DbSession
from app.collections.models import Collection
from app.collections.service import CollectionAccess
from app.dashboards.models import Dashboard
from app.questions.models import Question
from app.questions.service import can_view as can_view_question

router = APIRouter(tags=["search"])

_SCAN_LIMIT = 500  # har bir tur uchun nomi mos kelganlar (ruxsat tekshiruvidan oldin)


class SearchItem(BaseModel):
    type: Literal["question", "dashboard", "collection"]
    id: uuid.UUID
    name: str
    description: str | None
    collection_id: uuid.UUID | None
    updated_at: datetime


@router.get("/search", response_model=list[SearchItem])
def search(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[SearchItem]:
    """So'rov, dashboard va kolleksiyalarni nomi bo'yicha qidirish (faqat ko'ra oladiganlari)."""
    needle = q.strip().lower()
    access = CollectionAccess(db, user)
    items: list[SearchItem] = []

    questions = db.scalars(
        select(Question)
        .where(Question.org_id == user.org_id, func.lower(Question.name).contains(needle, autoescape=True))
        .limit(_SCAN_LIMIT)
    )
    items += [
        SearchItem(
            type="question",
            id=x.id,
            name=x.name,
            description=x.description,
            collection_id=x.collection_id,
            updated_at=x.updated_at,
        )
        for x in questions
        if can_view_question(db, user, x, access)
    ]
    dashboards = db.scalars(
        select(Dashboard)
        .where(Dashboard.org_id == user.org_id, func.lower(Dashboard.name).contains(needle, autoescape=True))
        .limit(_SCAN_LIMIT)
    )
    items += [
        SearchItem(
            type="dashboard",
            id=x.id,
            name=x.name,
            description=x.description,
            collection_id=x.collection_id,
            updated_at=x.updated_at,
        )
        for x in dashboards
        if access.can_view(x.collection_id)
    ]
    collections = db.scalars(
        select(Collection)
        .where(Collection.org_id == user.org_id, func.lower(Collection.name).contains(needle, autoescape=True))
        .limit(_SCAN_LIMIT)
    )
    items += [
        SearchItem(
            type="collection",
            id=x.id,
            name=x.name,
            description=None,
            collection_id=x.parent_id,
            updated_at=x.updated_at,
        )
        for x in collections
        if access.can_view(x.id) and not _foreign_personal(access, x, user.id)
    ]
    # Avval nomi qidiruv bilan boshlanadiganlar, keyin alifbo bo'yicha
    items.sort(key=lambda i: (not i.name.lower().startswith(needle), i.name.lower()))
    return items[:limit]


def _foreign_personal(access: CollectionAccess, collection: Collection, user_id: uuid.UUID) -> bool:
    root = access.root(collection.id)
    return root is not None and root.is_personal and root.owner_id != user_id
