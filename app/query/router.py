import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import select

from app.auth.deps import AnalystUser, DbSession
from app.core.errors import conflict, not_found
from app.datasources.service import get_source, require_access
from app.query import executor, service
from app.query.models import ExecutionStatus, QueryExecution, QueryMode
from app.query.schemas import CancelOut, CompileOut, CompileRequest, HistoryItem, RunOut, RunRequest
from app.questions.service import required_level
from app.users.models import Role

router = APIRouter(prefix="/query", tags=["query"])

HISTORY_LIMIT = 100


@router.post("/run", response_model=RunOut)
def run_query(body: RunRequest, user: AnalystUser, db: DbSession) -> RunOut:
    """SQL (faqat SELECT) yoki builder query_spec'ni bajaradi. SQL uchun manbada `sql` darajasi kerak."""
    ds = get_source(db, user.org_id, body.data_source_id)
    require_access(db, user, ds, required_level(body.mode))
    if body.mode == QueryMode.SQL:
        prepared = service.prepare_sql(db, ds, body.sql or "", body.parameters)
    else:
        assert body.query_spec is not None
        prepared = service.prepare_builder(db, user, ds, body.query_spec)
    return service.run(db, user, prepared, execution_id=body.execution_id, use_cache=body.use_cache)


@router.post("/compile", response_model=CompileOut)
def compile_query(body: CompileRequest, user: AnalystUser, db: DbSession) -> CompileOut:
    """query_spec'dan hosil bo'ladigan SQL ("SQL'ni ko'rish" tugmasi). So'rov bajarilmaydi."""
    ds = get_source(db, user.org_id, body.data_source_id)
    require_access(db, user, ds, required_level(QueryMode.BUILDER))
    return CompileOut(sql=service.prepare_builder(db, user, ds, body.query_spec).sql)


@router.post("/{execution_id}/cancel", response_model=CancelOut, status_code=status.HTTP_202_ACCEPTED)
def cancel_query(execution_id: uuid.UUID, user: AnalystUser, db: DbSession) -> CancelOut:
    """Bajarilayotgan so'rovni to'xtatadi. So'rovni boshlagan foydalanuvchi yoki Admin."""
    record = db.get(QueryExecution, execution_id)
    if record is None or record.org_id != user.org_id or (user.role != Role.ADMIN and record.user_id != user.id):
        raise not_found("So'rov")
    if record.status != ExecutionStatus.RUNNING:
        raise conflict("So'rov allaqachon tugagan")
    executor.request_cancel(execution_id)
    return CancelOut(execution_id=execution_id)


@router.get("/history", response_model=list[HistoryItem])
def query_history(
    user: AnalystUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=HISTORY_LIMIT)] = HISTORY_LIMIT
) -> list[QueryExecution]:
    """O'zining oxirgi so'rovlari (eng yangisi birinchi)."""
    query = (
        select(QueryExecution)
        .where(QueryExecution.user_id == user.id)
        .order_by(QueryExecution.started_at.desc())
        .limit(limit)
    )
    return list(db.scalars(query))
