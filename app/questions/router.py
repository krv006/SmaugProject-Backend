import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AnalystUser, CurrentUser, DbSession
from app.collections.models import Collection, CollectionLevel
from app.core.errors import AppError, ErrorCode, forbidden, not_found
from app.datasources.models import DataSource
from app.datasources.service import get_source, require_access
from app.query import service as query_service
from app.query.models import QueryMode
from app.query.schemas import RunOut
from app.query.spec import QuerySpec
from app.questions.models import Question
from app.questions.schemas import QuestionCreate, QuestionOut, QuestionUpdate, ResultsRequest
from app.questions.service import (
    can_edit,
    can_view,
    collection_levels,
    get_question,
    has_source_access,
    required_level,
    source_of,
)
from app.users.models import Role, User

router = APIRouter(prefix="/questions", tags=["questions"])


def _out(db: DbSession, user: User, question: Question) -> QuestionOut:
    visible = has_source_access(db, user, source_of(db, question), question.mode)
    return QuestionOut(
        id=question.id,
        name=question.name,
        description=question.description,
        collection_id=question.collection_id,
        data_source_id=question.data_source_id,
        mode=question.mode,
        sql=question.sql_text if visible else None,
        query_spec=question.query_spec if visible else None,
        viz_type=question.viz_type,
        viz_settings=question.viz_settings,
        cache_ttl=question.cache_ttl,
        result_columns=question.result_columns,
        created_by=question.created_by,
        created_at=question.created_at,
        updated_at=question.updated_at,
        can_edit=can_edit(db, user, question),
    )


def _check_collection(db: DbSession, user: User, collection_id: uuid.UUID) -> None:
    collection = db.get(Collection, collection_id)
    if collection is None or collection.org_id != user.org_id:
        raise not_found("Kolleksiya")
    if user.role != Role.ADMIN and CollectionLevel.EDIT not in collection_levels(db, user, collection_id):
        raise forbidden("Bu kolleksiyaga yozish ruxsati yo'q")


def _set_query(
    db: DbSession,
    user: User,
    question: Question,
    ds: DataSource,
    mode: QueryMode,
    sql: str | None,
    spec: QuerySpec | None,
) -> None:
    """So'rovni tekshirib yozadi: manba ruxsati, SQL validatsiyasi yoki kompilyatsiya."""
    require_access(db, user, ds, required_level(mode))
    if mode == QueryMode.SQL:
        query_service.prepare_sql(db, ds, sql or "")
        question.sql_text, question.query_spec, question.result_columns = sql, None, []
    else:
        assert spec is not None
        if question.id is not None and spec.source.question_id == question.id:
            raise AppError(ErrorCode.VALIDATION_ERROR, "Savol o'zini manba qila olmaydi", 422)
        prepared = query_service.prepare_builder(db, user, ds, spec)
        question.query_spec, question.sql_text = spec.model_dump(mode="json"), None
        question.result_columns = [{"name": c.name, "type": c.type.value} for c in prepared.columns or []]
    question.mode = mode


def _audit(db: DbSession, action: AuditAction, user: User, question: Question, request: Request) -> None:
    write_audit(
        db,
        action,
        user_id=user.id,
        entity_type="question",
        entity_id=question.id,
        details={"name": question.name, "mode": question.mode.value},
        request=request,
    )


@router.get("", response_model=list[QuestionOut])
def list_questions(
    user: CurrentUser,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> list[QuestionOut]:
    """Foydalanuvchi ko'ra oladigan saqlangan so'rovlar (nomi bo'yicha)."""
    query = select(Question).where(Question.org_id == user.org_id).order_by(Question.name)
    if search:
        query = query.where(func.lower(Question.name).contains(search.lower(), autoescape=True))
    return [_out(db, user, q) for q in db.scalars(query) if can_view(db, user, q)]


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(body: QuestionCreate, request: Request, user: AnalystUser, db: DbSession) -> QuestionOut:
    ds = get_source(db, user.org_id, body.data_source_id)
    if body.collection_id:
        _check_collection(db, user, body.collection_id)
    question = Question(
        org_id=user.org_id,
        data_source_id=ds.id,
        collection_id=body.collection_id,
        name=body.name,
        description=body.description,
        viz_type=body.viz_type,
        viz_settings=body.viz_settings,
        cache_ttl=body.cache_ttl,
        created_by=user.id,
    )
    _set_query(db, user, question, ds, body.mode, body.sql, body.query_spec)
    db.add(question)
    db.flush()
    _audit(db, AuditAction.QUESTION_CREATED, user, question, request)
    db.commit()
    db.refresh(question)
    return _out(db, user, question)


@router.get("/{question_id}", response_model=QuestionOut)
def read_question(question_id: uuid.UUID, user: CurrentUser, db: DbSession) -> QuestionOut:
    return _out(db, user, get_question(db, user, question_id))


@router.patch("/{question_id}", response_model=QuestionOut)
def update_question(
    question_id: uuid.UUID, body: QuestionUpdate, request: Request, user: AnalystUser, db: DbSession
) -> QuestionOut:
    question = get_question(db, user, question_id)
    if not can_edit(db, user, question):
        raise forbidden("Bu savolni tahrirlash ruxsati yo'q")
    data = body.model_dump(exclude_unset=True)

    if "collection_id" in data and data["collection_id"] != question.collection_id:
        if data["collection_id"]:
            _check_collection(db, user, data["collection_id"])
        question.collection_id = data["collection_id"]
    for name in ("name", "viz_type", "viz_settings"):
        if data.get(name) is not None:
            setattr(question, name, data[name])
    for name in ("description", "cache_ttl"):  # null qiymat ham ma'noli
        if name in data:
            setattr(question, name, data[name])

    if body.mode or body.sql or body.query_spec:
        mode = body.mode or question.mode
        matching = body.sql if mode == QueryMode.SQL else body.query_spec
        other = body.query_spec if mode == QueryMode.SQL else body.sql
        if not matching or other:
            raise AppError(ErrorCode.VALIDATION_ERROR, "mode'ga mos sql yoki query_spec berilishi kerak", 422)
        ds = source_of(db, question)
        if ds is None:
            raise not_found("Ma'lumot manbasi")
        _set_query(db, user, question, ds, mode, body.sql, body.query_spec)

    _audit(db, AuditAction.QUESTION_UPDATED, user, question, request)
    db.commit()
    db.refresh(question)
    return _out(db, user, question)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_question(question_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession) -> None:
    question = get_question(db, user, question_id)
    if not can_edit(db, user, question):
        raise forbidden("Bu savolni o'chirish ruxsati yo'q")
    _audit(db, AuditAction.QUESTION_DELETED, user, question, request)
    db.delete(question)
    db.commit()


@router.post("/{question_id}/results", response_model=RunOut)
def question_results(question_id: uuid.UUID, body: ResultsRequest, user: CurrentUser, db: DbSession) -> RunOut:
    """Saqlangan so'rov natijasi (kesh bilan). Viewer manbaga kirishsiz ham, kolleksiya ruxsati orqali."""
    question = get_question(db, user, question_id)
    ds = source_of(db, question)
    if ds is None:
        raise not_found("Ma'lumot manbasi")
    if question.mode == QueryMode.SQL:
        prepared = query_service.prepare_sql(db, ds, question.sql_text or "")
    else:
        spec = QuerySpec.model_validate(question.query_spec)
        prepared = query_service.prepare_builder(db, user, ds, spec, check_view=False)
    result = query_service.run(
        db,
        user,
        prepared,
        execution_id=body.execution_id,
        question_id=question.id,
        use_cache=body.use_cache,
        cache_ttl=question.cache_ttl,
        show_sql=has_source_access(db, user, ds, question.mode),
    )
    columns = [c.model_dump(mode="json") for c in result.columns]
    if columns != question.result_columns:
        question.result_columns = columns
        db.commit()
    return result
