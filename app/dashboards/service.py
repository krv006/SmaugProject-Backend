"""Dashboard ruxsatlari, kartalarni tekshirish va global filtrlarni kartalarga qo'llash.

Ruxsat dashboard turgan kolleksiyadan: ko'rish uchun view, tahrirlash uchun edit (Viewer hech qachon tahrirlamaydi).
Dashboardni ko'ra olgan foydalanuvchi uning kartalari natijasini ham ko'radi, hatto savolning o'z kolleksiyasiga
yoki manbaga ruxsati bo'lmasa ham: kartani qo'shgan muharrir shu savolni ko'ra olishi tekshiriladi.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collections.service import CollectionAccess
from app.core.errors import AppError, ErrorCode, not_found
from app.dashboards.models import CardType, Dashboard, DashboardCard
from app.dashboards.schemas import CardIn, DashboardFilter, FilterValue, check_op
from app.datasources.models import DataSource, DbColumn, DbTable, SemanticType
from app.fields.models import SemanticField
from app.fields.service import column_for_table
from app.query import service as query_service
from app.query import template
from app.query.models import QueryMode
from app.query.spec import Condition, FilterOp, GroupBy, OrderBy, QuerySpec, SpecSource
from app.questions.models import Question
from app.questions.service import can_view as can_view_question
from app.users.models import User

FILTER_COLUMN_TYPES: dict[str, set[SemanticType]] = {
    "date": {SemanticType.DATE, SemanticType.DATETIME},
    "number": {SemanticType.NUMBER},
    "category": {SemanticType.STRING, SemanticType.CATEGORY, SemanticType.ID, SemanticType.BOOLEAN},
    "text": {SemanticType.STRING, SemanticType.CATEGORY},
    "boolean": {SemanticType.BOOLEAN},
}
MAX_CATEGORY_VALUES = 1000
FILTER_VALUES_TTL = 300  # soniya (TZ v2: bog'liq filtr qiymatlari 5 daqiqa keshlanadi)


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


def tag_of(column: str) -> str | None:
    """Ulanish "{{teg}}" ko'rinishida bo'lsa, SQL savol tegi nomi."""
    match = template.TAG.fullmatch(column.strip())
    return match.group(1) if match else None


# Shablon tegiga beriladigan qiymat: ro'yxat (IN) yoki bitta qiymat. Nisbiy sana va oraliq teglarda yo'q.
_TAG_OPS = {FilterOp.IN, FilterOp.EQ, FilterOp.CONTAINS, FilterOp.GTE, FilterOp.LTE}


def card_mapping(
    db: Session, card: DashboardCard, filters: list[DashboardFilter], question: Question | None
) -> dict[str, str]:
    """Kartaning filtr ulanishlari: muharrir qo'lda ulagani, qolganlari maydon orqali avtomatik.

    Avtomatik ulanish faqat jadval ustidagi builder savolda: maydonning shu jadvaldagi ustuni olinadi.
    """
    mapping = dict(card.filter_mappings or {})
    table_id = _source_table_id(question) if question is not None else None
    if table_id is None:
        return mapping
    for item in filters:
        if item.id in mapping or item.field_id is None:
            continue
        column = column_for_table(db, item.field_id, table_id)
        if column is not None:
            mapping[item.id] = column
    return mapping


# ---------------------------------------------------------------- Saqlashda tekshirish


def validate_filters(db: Session, org_id: uuid.UUID, filters: list[DashboardFilter]) -> None:
    """Filtr ulangan maydon shu tashkilotniki va turi filtr turiga mos bo'lishi kerak."""
    for item in filters:
        if item.field_id is None:
            continue
        field = db.get(SemanticField, item.field_id)
        if field is None or field.org_id != org_id:
            raise invalid("Maydon topilmadi", filter_id=item.id, field_id=str(item.field_id))
        if field.type.value != item.type:
            raise invalid(
                f"'{item.type}' filtrini '{field.type.value}' maydoniga ulab bo'lmaydi",
                filter_id=item.id,
                field_type=field.type.value,
            )


def dashboards_using_field(db: Session, org_id: uuid.UUID, field_id: uuid.UUID) -> list[str]:
    rows = db.scalars(select(Dashboard).where(Dashboard.org_id == org_id))
    return sorted(d.name for d in rows if any(f.get("field_id") == str(field_id) for f in d.filters or []))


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
    validate_filters(db, user.org_id, filters)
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
            tag = tag_of(column)
            if tag is not None:
                if question.mode != QueryMode.SQL or tag not in template.tags_of(question.sql_text or ""):
                    raise invalid(f"SQL savolda bunday teg yo'q: {tag}", card=index, column=column)
                continue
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


@dataclass
class CardFilters:
    conditions: list[Condition] = field(default_factory=list)
    tags: dict[str, Any] = field(default_factory=dict)  # SQL savolning {{teg}} qiymatlari


def card_conditions(
    db: Session,
    dashboard: Dashboard,
    card: DashboardCard,
    question: Question,
    values: dict[str, FilterValue | None],
) -> CardFilters:
    """Filtr qiymatlari (berilmasa standart) -> kartaning ulangan ustunlari bo'yicha shartlar va teglar."""
    filters = filters_of(dashboard)
    known = {f.id for f in filters}
    unknown = sorted(set(values) - known)
    if unknown:
        raise invalid("Dashboardda bunday filtr yo'q", filter_ids=unknown)
    mapping = card_mapping(db, card, filters, question)
    result = CardFilters()
    for item in filters:
        value = values.get(item.id, item.default)  # aniq null: filtr o'chirilgan
        if value is None:
            if item.required:
                raise AppError(
                    ErrorCode.FILTER_REQUIRED, f"'{item.name}' filtrini tanlang", 422, details={"filter_id": item.id}
                )
            continue
        try:
            check_op(item.type, value)
        except ValueError as exc:
            raise invalid(str(exc), filter_id=item.id) from exc
        column = mapping.get(item.id)
        if not column:
            continue
        tag = tag_of(column)
        if tag is None:
            result.conditions.append(Condition(column=column, op=value.op, value=value.value))
        elif value.op in _TAG_OPS:
            result.tags[tag] = value.value
        else:
            raise invalid(f"'{value.op.value}' amali SQL tegiga qo'llanmaydi", filter_id=item.id, tag=tag)
    return result


def filter_values(db: Session, dashboard: Dashboard, filter_id: str) -> list[Any] | None:
    """Kategoriya filtri uchun dropdown: ulangan jadval ustunlarining keshlangan qiymatlari birlashmasi."""
    filters = filters_of(dashboard)
    item = next((f for f in filters if f.id == filter_id), None)
    if item is None:
        raise not_found("Filtr")
    values: set[Any] = set()
    found = False
    for card in dashboard.cards:
        question = db.get(Question, card.question_id) if card.question_id else None
        table_id = _source_table_id(question) if question is not None else None
        if table_id is None:
            continue
        column_name = card_mapping(db, card, filters, question).get(filter_id)
        if not column_name:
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


def live_filter_values(
    db: Session,
    user: User,
    dashboard: Dashboard,
    filter_id: str,
    values: dict[str, FilterValue | None],
    q: str | None,
) -> list[Any] | None:
    """Bog'liq filtr qiymatlari: ulangan jadvallardan SELECT DISTINCT, ota-filtrlar va qidiruv bilan.

    Ota-filtr ustuni shu jadvalda bo'lmasa, jadval o'tkazib yuboriladi (TZ: ikki ustun bir jadvalda).
    Builder kartasi topilmasa, keshlangan qiymatlar qaytadi.
    """
    filters = filters_of(dashboard)
    by_id = {f.id: f for f in filters}
    item = by_id.get(filter_id)
    if item is None:
        raise not_found("Filtr")
    if item.type not in ("category", "text"):
        raise invalid("Qiymatlar ro'yxati faqat category va text filtrlari uchun", filter_id=filter_id)

    seen: set[tuple[uuid.UUID, str, str]] = set()
    collected: set[Any] = set()
    queried = False
    for card in dashboard.cards:
        question = db.get(Question, card.question_id) if card.question_id else None
        table_id = _source_table_id(question) if question is not None else None
        if question is None or table_id is None:
            continue
        mapping = card_mapping(db, card, filters, question)
        column = mapping.get(filter_id)
        if column is None:
            continue
        conditions: list[Condition] = []
        skip = False
        for parent_id in item.depends_on:
            parent_value = values.get(parent_id, by_id[parent_id].default)
            if parent_value is None:
                continue
            parent_column = mapping.get(parent_id)
            if parent_column is None:
                skip = True
                break
            conditions.append(Condition(column=parent_column, op=parent_value.op, value=parent_value.value))
        if skip:
            continue
        if q:
            conditions.append(Condition(column=column, op=FilterOp.CONTAINS, value=q))
        key = (table_id, column, repr([c.model_dump(mode="json") for c in conditions]))
        if key in seen:
            continue
        seen.add(key)
        ds = db.get(DataSource, question.data_source_id) if question.data_source_id else None
        if ds is None:
            continue
        spec = QuerySpec(
            source=SpecSource(table_id=table_id),
            filters=list(conditions),
            group_by=[GroupBy(column=column)],
            order_by=[OrderBy(by=column)],
            limit=MAX_CATEGORY_VALUES,
        )
        prepared = query_service.prepare_builder(db, user, ds, spec, check_view=False)
        rows = query_service.fetch(prepared, ttl=FILTER_VALUES_TTL)
        collected.update(row[0] for row in rows.rows if row[0] is not None)
        queried = True
    if not queried:
        cached = filter_values(db, dashboard, filter_id)
        if cached is None or not q:
            return cached
        needle = q.lower()
        return [v for v in cached if needle in str(v).lower()]
    ordered = sorted(collected, key=lambda v: (str(type(v)), v))
    return ordered[:MAX_CATEGORY_VALUES]


def dashboards_in(db: Session, collection_id: uuid.UUID) -> list[Dashboard]:
    return list(db.scalars(select(Dashboard).where(Dashboard.collection_id == collection_id).order_by(Dashboard.name)))
