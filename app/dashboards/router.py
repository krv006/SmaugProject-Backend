import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AnalystUser, CurrentUser, DbSession
from app.collections.service import CollectionAccess, personal_collection, require_edit
from app.core.errors import AppError, ErrorCode, forbidden, not_found
from app.dashboards.models import Dashboard, DashboardCard
from app.dashboards.schemas import (
    CardIn,
    CardOut,
    CardQuestion,
    CardResultsRequest,
    DashboardCreate,
    DashboardOut,
    DashboardSummary,
    DashboardUpdate,
    FilterValue,
    FilterValuesOut,
    FilterValuesRequest,
)
from app.dashboards.service import (
    can_edit,
    card_conditions,
    card_mapping,
    filter_values,
    filters_of,
    get_card,
    get_dashboard,
    live_filter_values,
    validate_cards,
)
from app.query import service as query_service
from app.query.schemas import RunOut
from app.questions.export import EXPORT_RESPONSES, ExportFormat
from app.questions.models import Question
from app.questions.router import export_response
from app.questions.run import prepare_question
from app.questions.service import has_source_access
from app.users.models import User

router = APIRouter(prefix="/dashboards", tags=["dashboards"])

_FILTERS_ADAPTER = TypeAdapter(dict[str, FilterValue | None])


def _summary(dashboard: Dashboard, access: CollectionAccess) -> DashboardSummary:
    return DashboardSummary(
        id=dashboard.id,
        name=dashboard.name,
        description=dashboard.description,
        collection_id=dashboard.collection_id,
        refresh_interval=dashboard.refresh_interval,
        created_by=dashboard.created_by,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
        can_edit=can_edit(access, dashboard),
    )


def _card_out(db: DbSession, card: DashboardCard, dashboard: Dashboard) -> CardOut:
    question = db.get(Question, card.question_id) if card.question_id else None
    return CardOut(
        id=card.id,
        card_type=card.card_type,
        question_id=card.question_id,
        question=CardQuestion(
            id=question.id,
            name=question.name,
            description=question.description,
            viz_type=question.viz_type,
            viz_settings=question.viz_settings,
            result_columns=question.result_columns,
        )
        if question is not None
        else None,
        text=card.text,
        layout=card.layout,
        filter_mappings=card.filter_mappings,
        effective_mappings=card_mapping(db, card, filters_of(dashboard), question),
    )


def _out(db: DbSession, dashboard: Dashboard, access: CollectionAccess) -> DashboardOut:
    return DashboardOut(
        **_summary(dashboard, access).model_dump(),
        filters=filters_of(dashboard),
        cards=[_card_out(db, c, dashboard) for c in dashboard.cards],
    )


def _set_cards(dashboard: Dashboard, cards: list[CardIn]) -> None:
    existing = {c.id: c for c in dashboard.cards}
    keep: list[DashboardCard] = []
    for position, item in enumerate(cards):
        card = existing.get(item.id) if item.id else None
        if card is None:
            card = DashboardCard(card_type=item.card_type)
        card.card_type = item.card_type
        card.question_id = item.question_id
        card.text = item.text
        card.layout = item.layout.model_dump()
        card.filter_mappings = dict(item.filter_mappings)
        card.position = position
        keep.append(card)
    dashboard.cards = keep  # ro'yxatda yo'q kartalar o'chiriladi (delete-orphan)


def _audit(db: DbSession, action: AuditAction, user: User, dashboard: Dashboard, request: Request) -> None:
    write_audit(
        db,
        action,
        user_id=user.id,
        entity_type="dashboard",
        entity_id=dashboard.id,
        details={"name": dashboard.name, "cards": len(dashboard.cards)},
        request=request,
    )


@router.get("", response_model=list[DashboardSummary])
def list_dashboards(
    user: CurrentUser,
    db: DbSession,
    search: Annotated[str | None, Query(max_length=200)] = None,
    collection_id: uuid.UUID | None = None,
) -> list[DashboardSummary]:
    """Foydalanuvchi ko'ra oladigan dashboardlar (nomi bo'yicha)."""
    access = CollectionAccess(db, user)
    query = select(Dashboard).where(Dashboard.org_id == user.org_id).order_by(Dashboard.name)
    if search:
        query = query.where(func.lower(Dashboard.name).contains(search.lower(), autoescape=True))
    if collection_id:
        query = query.where(Dashboard.collection_id == collection_id)
    return [_summary(d, access) for d in db.scalars(query) if access.can_view(d.collection_id)]


@router.post("", response_model=DashboardOut, status_code=status.HTTP_201_CREATED)
def create_dashboard(body: DashboardCreate, request: Request, user: AnalystUser, db: DbSession) -> DashboardOut:
    access = CollectionAccess(db, user)
    if body.collection_id is None:
        collection_id = personal_collection(db, user).id
        db.flush()
        access = CollectionAccess(db, user)
    else:
        require_edit(db, user, body.collection_id, access)
        collection_id = body.collection_id
    if any(c.id is not None for c in body.cards):
        raise AppError(ErrorCode.VALIDATION_ERROR, "Yangi dashboard kartalarida id bo'lmaydi", 422)
    validate_cards(db, user, body.cards, body.filters, {}, access)
    dashboard = Dashboard(
        org_id=user.org_id,
        collection_id=collection_id,
        name=body.name,
        description=body.description,
        filters=[f.model_dump(mode="json") for f in body.filters],
        refresh_interval=body.refresh_interval,
        created_by=user.id,
    )
    db.add(dashboard)
    _set_cards(dashboard, body.cards)
    db.flush()
    _audit(db, AuditAction.DASHBOARD_CREATED, user, dashboard, request)
    db.commit()
    db.refresh(dashboard)
    return _out(db, dashboard, access)


@router.get("/{dashboard_id}", response_model=DashboardOut)
def read_dashboard(dashboard_id: uuid.UUID, user: CurrentUser, db: DbSession) -> DashboardOut:
    access = CollectionAccess(db, user)
    return _out(db, get_dashboard(db, user, dashboard_id, access), access)


@router.patch("/{dashboard_id}", response_model=DashboardOut)
def update_dashboard(
    dashboard_id: uuid.UUID, body: DashboardUpdate, request: Request, user: AnalystUser, db: DbSession
) -> DashboardOut:
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    if not can_edit(access, dashboard):
        raise forbidden("Bu dashboardni tahrirlash ruxsati yo'q")
    data = body.model_dump(exclude_unset=True)

    if data.get("collection_id") and data["collection_id"] != dashboard.collection_id:
        require_edit(db, user, data["collection_id"], access)
        dashboard.collection_id = data["collection_id"]
    for name in ("name", "refresh_interval"):
        if data.get(name) is not None:
            setattr(dashboard, name, data[name])
    if "description" in data:
        dashboard.description = data["description"]

    filters = body.filters if body.filters is not None else filters_of(dashboard)
    if body.cards is not None:
        cards = body.cards
    else:
        # Faqat filtrlar o'zgardi: o'chirilgan filtrlarning ulanishlari olib tashlanadi, qolganlari qayta
        # tekshiriladi (masalan, filtr turi o'zgargan bo'lsa)
        ids = {f.id for f in filters}
        for card in dashboard.cards:
            card.filter_mappings = {k: v for k, v in (card.filter_mappings or {}).items() if k in ids}
        cards = [
            CardIn(
                id=c.id,
                card_type=c.card_type,
                question_id=c.question_id,
                text=c.text,
                layout=c.layout,
                filter_mappings=c.filter_mappings,
            )
            for c in dashboard.cards
            if c.question_id is not None or c.card_type != "viz"
        ]
    if body.filters is not None or body.cards is not None:
        existing = {c.id: c for c in dashboard.cards}
        validate_cards(db, user, cards, filters, existing, access)
        dashboard.filters = [f.model_dump(mode="json") for f in filters]
    if body.cards is not None:
        _set_cards(dashboard, body.cards)

    _audit(db, AuditAction.DASHBOARD_UPDATED, user, dashboard, request)
    db.commit()
    db.refresh(dashboard)
    return _out(db, dashboard, access)


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dashboard(dashboard_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession) -> None:
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    if not can_edit(access, dashboard):
        raise forbidden("Bu dashboardni o'chirish ruxsati yo'q")
    _audit(db, AuditAction.DASHBOARD_DELETED, user, dashboard, request)
    db.delete(dashboard)
    db.commit()


# ---------------------------------------------------------------- Kartalar natijasi


def _card_question(db: DbSession, card: DashboardCard) -> Question:
    question = db.get(Question, card.question_id) if card.question_id else None
    if question is None:
        raise not_found("Savol")
    return question


def _run_card(
    db: DbSession,
    user: User,
    dashboard: Dashboard,
    card: DashboardCard,
    values: dict[str, FilterValue | None],
    *,
    execution_id: uuid.UUID | None = None,
    use_cache: bool = True,
) -> tuple[Question, RunOut]:
    question = _card_question(db, card)
    applied = card_conditions(db, dashboard, card, question, values)
    prepared = prepare_question(db, user, question, applied.conditions, applied.tags)
    result = query_service.run(
        db,
        user,
        prepared,
        execution_id=execution_id,
        question_id=question.id,
        use_cache=use_cache,
        cache_ttl=question.cache_ttl,
        show_sql=has_source_access(db, user, prepared.source, question.mode),
    )
    return question, result


@router.post("/{dashboard_id}/cards/{card_id}/results", response_model=RunOut)
def card_results(
    dashboard_id: uuid.UUID, card_id: uuid.UUID, body: CardResultsRequest, user: CurrentUser, db: DbSession
) -> RunOut:
    """Karta natijasi dashboard filtrlari bilan (kesh bilan). Har bir karta alohida so'raladi."""
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    card = get_card(dashboard, card_id)
    _, result = _run_card(
        db, user, dashboard, card, body.filters, execution_id=body.execution_id, use_cache=body.use_cache
    )
    return result


@router.get("/{dashboard_id}/cards/{card_id}/export", response_class=Response, responses=EXPORT_RESPONSES)
def export_card(
    dashboard_id: uuid.UUID,
    card_id: uuid.UUID,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    format: Annotated[ExportFormat, Query()] = "csv",  # noqa: A002
    filters: Annotated[
        str | None, Query(max_length=20_000, description='JSON: {"filter_id": {"op", "value"} | null}')
    ] = None,
) -> Response:
    """Karta natijasini joriy filtrlar bilan CSV yoki XLSX'ga yuklab olish."""
    try:
        values = _FILTERS_ADAPTER.validate_python(json.loads(filters)) if filters else {}
    except (ValueError, ValidationError) as exc:
        raise AppError(ErrorCode.VALIDATION_ERROR, "filters JSON noto'g'ri", 422) from exc
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    card = get_card(dashboard, card_id)
    question, result = _run_card(db, user, dashboard, card, values)
    return export_response(db, user, request, question, result, format, dashboard_id=dashboard.id)


@router.get("/{dashboard_id}/filters/{filter_id}/values", response_model=FilterValuesOut)
def dashboard_filter_values(
    dashboard_id: uuid.UUID, filter_id: str, user: CurrentUser, db: DbSession
) -> FilterValuesOut:
    """Kategoriya filtri dropdown'i uchun qiymatlar (ulangan ustunlarning keshlangan qiymatlari)."""
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    return FilterValuesOut(filter_id=filter_id, values=filter_values(db, dashboard, filter_id))


@router.post("/{dashboard_id}/filters/{filter_id}/values", response_model=FilterValuesOut)
def dashboard_filter_live_values(
    dashboard_id: uuid.UUID, filter_id: str, body: FilterValuesRequest, user: CurrentUser, db: DbSession
) -> FilterValuesOut:
    """Bog'liq (kaskad) filtr qiymatlari: ota-filtrlar tanlovi va qidiruv bilan, bazadan (5 daqiqa kesh)."""
    access = CollectionAccess(db, user)
    dashboard = get_dashboard(db, user, dashboard_id, access)
    values = live_filter_values(db, user, dashboard, filter_id, body.filters, body.q)
    return FilterValuesOut(filter_id=filter_id, values=values)
