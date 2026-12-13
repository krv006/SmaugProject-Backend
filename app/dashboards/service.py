"""Dashboard ruxsatlari, kartalarni tekshirish va global filtrlarni kartalarga qo'llash.

Ruxsat dashboard turgan kolleksiyadan: ko'rish uchun view, tahrirlash uchun edit (Viewer hech qachon tahrirlamaydi).
Dashboardni ko'ra olgan foydalanuvchi uning kartalari natijasini ham ko'radi, hatto savolning o'z kolleksiyasiga
yoki manbaga ruxsati bo'lmasa ham: kartani qo'shgan muharrir shu savolni ko'ra olishi tekshiriladi.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collections.service import CollectionAccess
from app.core.errors import AppError, ErrorCode, not_found
from app.dashboards.models import CardType, Dashboard, DashboardCard
from app.dashboards.schemas import CardIn, DashboardFilter, FilterValue, check_op
from app.datasources.models import DataSource, DbColumn, DbTable, SemanticType
from app.query.models import QueryMode
from app.query.spec import Condition, QuerySpec
from app.questions.models import Question
from app.questions.service import can_view as can_view_question
from app.users.models import User

FILTER_COLUMN_TYPES: dict[str, set[SemanticType]] = {
    "date": {SemanticType.DATE, SemanticType.DATETIME},
    "number": {SemanticType.NUMBER},
    "category": {SemanticType.STRING, SemanticType.CATEGORY, SemanticType.ID, SemanticType.BOOLEAN},
}
MAX_CATEGORY_VALUES = 1000


def invalid(message: str, **details: Any) -> AppError:
    return AppError(ErrorCode.VALIDATION_ERROR, message, 422, details=details)


def can_view(access: CollectionAccess, dashboard: Dashboard) -> bool:
    return access.can_view(dashboard.collection_id)


def can_edit(access: CollectionAccess, dashboard: Dashboard) -> bool:
    return access.can_edit(dashboard.collection_id)


def get_dashboard(db: Session, user: User, dashboard_id: uuid.UUID, access: CollectionAccess) -> Dashboard:
    """Ko'rish ruxsati bo'lmasa ham 404: boshqa kolleksiyadagi dashboard borligi oshkor qilinmaydi."""
    dashboard = db.get(Dashboard, dashboard_id)
    if dashboard is None or dashboard.org_id != user.org_id or not can_view(access, dashboard):
        raise not_found("Dashboard")
    return dashboard


def get_card(dashboard: Dashboard, card_id: uuid.UUID) -> DashboardCard:
    for card in dashboard.cards:
        if card.id == card_id:
            return card
    raise not_found("Karta")


def filters_of(dashboard: Dashboard) -> list[DashboardFilter]:
    return [DashboardFilter.model_validate(f) for f in dashboard.filters or []]


# ---------------------------------------------------------------- Ustunlar


def _table_columns(db: Session, table_id: uuid.UUID, org_id: uuid.UUID) -> dict[str, DbColumn]:
    table = db.get(DbTable, table_id)
    if table is None or not table.is_active:
        return {}
    ds = db.get(DataSource, table.data_source_id)
    if ds is None or ds.org_id != org_id:
        return {}
    return {c.name: c for c in table.columns if c.is_active}


def _source_table_id(question: Question) -> uuid.UUID | None:
    if question.mode != QueryMode.BUILDER or not question.query_spec:
        return None
    spec = QuerySpec.model_validate(question.query_spec)
    return spec.source.table_id


def filterable_columns(db: Session, question: Question) -> dict[str, SemanticType]:
    """Dashboard filtri ulanishi mumkin bo'lgan ustunlar.

    Builder savol: manba jadval (yoki manba savol natijasi) ustunlari, agregatsiyadan oldingi.
    SQL savol: natija ustunlari (savol kamida bir marta bajarilgan bo'lishi kerak).
    """
    table_id = _source_table_id(question)
    if table_id is not None:
        return {name: c.semantic_type for name, c in _table_columns(db, table_id, question.org_id).items()}
    if question.mode == QueryMode.BUILDER and question.query_spec:
        source_id = QuerySpec.model_validate(question.query_spec).source.question_id
        source = db.get(Question, source_id) if source_id else None
        result_columns = source.result_columns if source is not None else []
    else:
        result_columns = question.result_columns
    return {c["name"]: SemanticType(c["type"]) for c in result_columns or []}


# ---------------------------------------------------------------- Saqlashda tekshirish


def validate_cards(
    db: Session,
    user: User,
    cards: list[CardIn],
    filters: list[DashboardFilter],
    existing: dict[uuid.UUID, DashboardCard],
    access: CollectionAccess,
) -> dict[uuid.UUID, Question]:
    """Kartalarni tekshiradi; savollar lug'atini qaytaradi.

    Yangi qo'shilgan (yoki savoli almashtirilgan) kartadagi savolni muharrir ko'ra olishi kerak. Avvaldan
    turgan karta tekshirilmaydi: boshqa muharrir kartalarni surishi mumkin.
    """
    filter_types = {f.id: f.type for f in filters}
    questions: dict[uuid.UUID, Question] = {}
    for index, card in enumerate(cards):
        if card.id is not None and card.id not in existing:
            raise not_found("Karta")
        if card.card_type != CardType.VIZ:
            continue
        assert card.question_id is not None
        question = db.get(Question, card.question_id)
        if question is None or question.org_id != user.org_id:
            raise not_found("Savol")
        previous = existing.get(card.id) if card.id else None
        is_new = previous is None or previous.question_id != question.id
        if is_new and not can_view_question(db, user, question, access):
            raise not_found("Savol")
        questions[question.id] = question

        if not card.filter_mappings:
            continue
        columns = filterable_columns(db, question)
        for filter_id, column in card.filter_mappings.items():
            filter_type = filter_types.get(filter_id)
            if filter_type is None:
                raise invalid(f"Filtr topilmadi: {filter_id}", card=index, filter_id=filter_id)
            if not columns:
                raise invalid(
                    "Savol ustunlari noma'lum: SQL savol natijasini avval bir marta oching",
                    card=index,
                    question_id=str(question.id),
                )
            semantic = columns.get(column)
            if semantic is None:
                raise invalid(f"Ustun topilmadi: {column}", card=index, column=column, available=sorted(columns))
            if semantic not in FILTER_COLUMN_TYPES[filter_type]:
                raise invalid(
                    f"'{column}' ustuniga '{filter_type}' filtrini ulab bo'lmaydi",
                    card=index,
                    column=column,
                    column_type=semantic.value,
                )
    return questions


# ---------------------------------------------------------------- Bajarishda


def card_conditions(
    dashboard: Dashboard, card: DashboardCard, values: dict[str, FilterValue | None]
) -> list[Condition]:
    """Filtr qiymatlari (berilmasa standart) -> kartaning ulangan ustunlari bo'yicha shartlar."""
    filters = filters_of(dashboard)
    known = {f.id for f in filters}
    unknown = sorted(set(values) - known)
    if unknown:
        raise invalid("Dashboardda bunday filtr yo'q", filter_ids=unknown)
    conditions: list[Condition] = []
    for item in filters:
        value = values.get(item.id, item.default)  # aniq null: filtr o'chirilgan
        if value is None:
            continue
        try:
            check_op(item.type, value)
        except ValueError as exc:
            raise invalid(str(exc), filter_id=item.id) from exc
        column = (card.filter_mappings or {}).get(item.id)
        if column:
            conditions.append(Condition(column=column, op=value.op, value=value.value))
    return conditions


def filter_values(db: Session, dashboard: Dashboard, filter_id: str) -> list[Any] | None:
    """Kategoriya filtri uchun dropdown: ulangan jadval ustunlarining keshlangan qiymatlari birlashmasi."""
    item = next((f for f in filters_of(dashboard) if f.id == filter_id), None)
    if item is None:
        raise not_found("Filtr")
    values: set[Any] = set()
    found = False
    for card in dashboard.cards:
        column_name = (card.filter_mappings or {}).get(filter_id)
        if not column_name or card.question_id is None:
            continue
        question = db.get(Question, card.question_id)
        table_id = _source_table_id(question) if question is not None else None
        if table_id is None:
            continue
        column = _table_columns(db, table_id, dashboard.org_id).get(column_name)
        if column is None or column.cached_values is None:
            continue
        found = True
        values.update(v for v in column.cached_values if v is not None)
    if not found:
        return None
    ordered = sorted(values, key=lambda v: (str(type(v)), v))
    return ordered[:MAX_CATEGORY_VALUES]


def dashboards_in(db: Session, collection_id: uuid.UUID) -> list[Dashboard]:
    return list(db.scalars(select(Dashboard).where(Dashboard.collection_id == collection_id).order_by(Dashboard.name)))
