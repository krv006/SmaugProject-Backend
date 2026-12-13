import json
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.dashboards.models import CardType
from app.query.schemas import ResultColumn
from app.query.spec import FilterOp
from app.questions.models import VizType

FilterType = Literal["date", "category", "number"]
RefreshInterval = Literal[0, 1, 5, 15, 60]
FilterId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,40}$")]
ColumnName = Annotated[str, StringConstraints(min_length=1, max_length=255)]

# Filtr turiga qarab ruxsat etilgan operatorlar (TZ: sana oralig'i, kategoriya, son oralig'i)
FILTER_OPS: dict[str, set[FilterOp]] = {
    "date": {FilterOp.BETWEEN, FilterOp.LAST_DAYS, FilterOp.LAST_MONTHS, FilterOp.THIS_MONTH, FilterOp.THIS_YEAR},
    "category": {FilterOp.EQ, FilterOp.IN},
    "number": {FilterOp.BETWEEN, FilterOp.GTE, FilterOp.LTE, FilterOp.EQ},
}
MAX_TEXT = 10_000
MAX_CARDS = 50
MAX_FILTERS = 20


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FilterValue(_Strict):
    """Filtr qiymati: operator va qiymat (oraliq uchun [boshi, oxiri], ro'yxat uchun [..])."""

    op: FilterOp
    value: Any = None

    @field_validator("value")
    @classmethod
    def _small(cls, value: Any) -> Any:
        if len(json.dumps(value, default=str)) > 20_000:
            raise ValueError("Filtr qiymati juda katta")
        return value


def check_op(filter_type: str, value: FilterValue) -> None:
    if value.op not in FILTER_OPS[filter_type]:
        allowed = ", ".join(sorted(op.value for op in FILTER_OPS[filter_type]))
        raise ValueError(f"'{filter_type}' filtri uchun operator: {allowed}")


class DashboardFilter(_Strict):
    id: FilterId
    name: str = Field(min_length=1, max_length=100)
    type: FilterType
    default: FilterValue | None = None

    @model_validator(mode="after")
    def _default_op(self) -> "DashboardFilter":
        if self.default is not None:
            check_op(self.type, self.default)
        return self


class Layout(_Strict):
    x: int = Field(ge=0, le=11)
    y: int = Field(ge=0, le=10_000)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def _fits(self) -> "Layout":
        if self.x + self.w > 12:
            raise ValueError("Karta 12 ustunli gridga sig'maydi (x + w <= 12)")
        return self


class CardIn(_Strict):
    id: uuid.UUID | None = Field(None, description="Mavjud karta; null: yangi karta")
    card_type: CardType
    question_id: uuid.UUID | None = None
    text: str | None = Field(None, max_length=MAX_TEXT, description="Markdown, faqat text kartada")
    layout: Layout
    filter_mappings: dict[FilterId, ColumnName] = Field(
        default_factory=dict, max_length=MAX_FILTERS, description="{filter_id: ustun nomi}"
    )

    @model_validator(mode="after")
    def _by_type(self) -> "CardIn":
        if self.card_type == CardType.VIZ:
            if self.question_id is None or self.text is not None:
                raise ValueError("viz kartada question_id bo'ladi, text bo'lmaydi")
        elif self.question_id is not None or self.filter_mappings:
            raise ValueError("text kartada question_id va filter_mappings bo'lmaydi")
        return self


def _unique_filters(filters: list[DashboardFilter]) -> list[DashboardFilter]:
    ids = [f.id for f in filters]
    if len(set(ids)) != len(ids):
        raise ValueError("Filtr id'lari takrorlanmasligi kerak")
    return filters


def _unique_cards(cards: list[CardIn]) -> list[CardIn]:
    ids = [c.id for c in cards if c.id is not None]
    if len(set(ids)) != len(ids):
        raise ValueError("Karta id'lari takrorlanmasligi kerak")
    return cards


class DashboardCreate(_Strict):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    collection_id: uuid.UUID | None = Field(None, description="null: shaxsiy kolleksiya")
    filters: list[DashboardFilter] = Field(default_factory=list, max_length=MAX_FILTERS)
    refresh_interval: RefreshInterval = Field(0, description="Daqiqa; 0: o'chirilgan")
    cards: list[CardIn] = Field(default_factory=list, max_length=MAX_CARDS)

    @field_validator("filters")
    @classmethod
    def _filters(cls, value: list[DashboardFilter]) -> list[DashboardFilter]:
        return _unique_filters(value)

    @field_validator("cards")
    @classmethod
    def _cards(cls, value: list[CardIn]) -> list[CardIn]:
        return _unique_cards(value)


class DashboardUpdate(_Strict):
    """Faqat berilgan maydonlar o'zgaradi. cards berilsa, kartalar ro'yxati to'liq almashtiriladi."""

    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    collection_id: uuid.UUID | None = None
    filters: list[DashboardFilter] | None = Field(None, max_length=MAX_FILTERS)
    refresh_interval: RefreshInterval | None = None
    cards: list[CardIn] | None = Field(None, max_length=MAX_CARDS)

    @field_validator("filters")
    @classmethod
    def _filters(cls, value: list[DashboardFilter] | None) -> list[DashboardFilter] | None:
        return None if value is None else _unique_filters(value)

    @field_validator("cards")
    @classmethod
    def _cards(cls, value: list[CardIn] | None) -> list[CardIn] | None:
        return None if value is None else _unique_cards(value)


class CardQuestion(BaseModel):
    """Karta savoli: SQL va query_spec ko'rsatilmaydi (Viewer ham ko'radi)."""

    id: uuid.UUID
    name: str
    description: str | None
    viz_type: VizType
    viz_settings: dict[str, Any]
    result_columns: list[ResultColumn]


class CardOut(BaseModel):
    id: uuid.UUID
    card_type: CardType
    question_id: uuid.UUID | None
    question: CardQuestion | None = Field(description="null: text karta yoki savol o'chirilgan")
    text: str | None
    layout: dict[str, int]
    filter_mappings: dict[str, str]


class DashboardSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    collection_id: uuid.UUID
    refresh_interval: int
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    can_edit: bool


class DashboardOut(DashboardSummary):
    filters: list[DashboardFilter]
    cards: list[CardOut]


class CardResultsRequest(_Strict):
    filters: dict[FilterId, FilterValue | None] = Field(
        default_factory=dict,
        max_length=MAX_FILTERS,
        description="{filter_id: qiymat}. Berilmagan filtr: standart qiymati; null: filtr o'chirilgan",
    )
    execution_id: uuid.UUID | None = None
    use_cache: bool = True


class FilterValuesOut(BaseModel):
    filter_id: str
    values: list[Any] | None = Field(description="null: qiymatlar keshlanmagan (ko'p yoki hali skanerlanmagan)")
