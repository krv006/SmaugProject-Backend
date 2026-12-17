"""Saqlangan savolni (qo'shimcha dashboard filtrlari bilan) bajarishga tayyorlash."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.query import service as query_service
from app.query.models import QueryMode
from app.query.spec import Condition, QuerySpec, SpecSource
from app.questions.models import Question
from app.questions.service import source_of
from app.users.models import User


def prepare_question(
    db: Session,
    user: User,
    question: Question,
    extra: list[Condition] | None = None,
    tags: dict[str, Any] | None = None,
) -> query_service.Prepared:
    """extra: dashboard filtrlari. Builder savolda manba ustunlariga (agregatsiyadan oldin) qo'shiladi,
    SQL savolda esa natija ichki so'rov qilinib, uning ustunlari bo'yicha filtrlanadi.
    tags: SQL savolning {{teg}} qiymatlari (bind parametr bo'lib so'rov ichiga tushadi)."""
    ds = source_of(db, question)
    if ds is None:
        raise not_found("Ma'lumot manbasi")
    if question.mode == QueryMode.BUILDER:
        spec = QuerySpec.model_validate(question.query_spec)
        if extra:
            spec = spec.model_copy(update={"filters": [*spec.filters, *extra]})
        return query_service.prepare_builder(db, user, ds, spec, check_view=False)
    if not extra:
        return query_service.prepare_sql(db, ds, question.sql_text or "", tags)
    wrapper = QuerySpec(source=SpecSource(question_id=question.id))
    wrapper = wrapper.model_copy(update={"filters": extra})
    return query_service.prepare_builder(db, user, ds, wrapper, check_view=False, values=tags)
