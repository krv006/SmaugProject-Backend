"""Maydonlar katalogi: tekshirish va maydonni kartadagi ustunga aylantirish."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorCode, not_found
from app.datasources.models import DataSource, DbColumn, DbTable, SemanticType
from app.fields.models import FieldType, SemanticField, SemanticFieldColumn
from app.fields.schemas import FieldColumnOut, FieldOut

# Maydon turiga qaysi ustun turlari ulanadi (dashboard filtri turlari bilan bir xil)
COMPATIBLE: dict[FieldType, set[SemanticType]] = {
    FieldType.CATEGORY: {SemanticType.STRING, SemanticType.CATEGORY, SemanticType.ID, SemanticType.BOOLEAN},
    FieldType.DATE: {SemanticType.DATE, SemanticType.DATETIME},
    FieldType.NUMBER: {SemanticType.NUMBER},
    FieldType.TEXT: {SemanticType.STRING, SemanticType.CATEGORY},
    FieldType.BOOLEAN: {SemanticType.BOOLEAN},
}


def invalid(message: str, **details: Any) -> AppError:
    return AppError(ErrorCode.VALIDATION_ERROR, message, 422, details=details)


def get_field(db: Session, org_id: uuid.UUID, field_id: uuid.UUID) -> SemanticField:
    field = db.get(SemanticField, field_id)
    if field is None or field.org_id != org_id:
        raise not_found("Maydon")
    return field


def org_fields(db: Session, org_id: uuid.UUID) -> dict[uuid.UUID, SemanticField]:
    rows = db.scalars(select(SemanticField).where(SemanticField.org_id == org_id))
    return {f.id: f for f in rows}


def load_columns(db: Session, org_id: uuid.UUID, column_ids: list[uuid.UUID], field_type: FieldType) -> list[DbColumn]:
    """Ustunlar shu tashkilotniki va maydon turiga mos ekanini tekshiradi."""
    unique = list(dict.fromkeys(column_ids))
    if not unique:
        return []
    rows = db.execute(
        select(DbColumn, DataSource.org_id)
        .join(DbTable, DbTable.id == DbColumn.table_id)
        .join(DataSource, DataSource.id == DbTable.data_source_id)
        .where(DbColumn.id.in_(unique))
    ).all()
    found = {column.id: column for column, owner in rows if owner == org_id}
    missing = [str(c) for c in unique if c not in found]
    if missing:
        raise invalid("Ustun topilmadi", column_ids=missing)
    wrong = [str(c.id) for c in found.values() if c.semantic_type not in COMPATIBLE[field_type]]
    if wrong:
        allowed = sorted(t.value for t in COMPATIBLE[field_type])
        raise invalid(f"Bu ustunlarni '{field_type.value}' maydoniga ulab bo'lmaydi", column_ids=wrong, allowed=allowed)
    return [found[c] for c in unique]


def to_out(db: Session, field: SemanticField) -> FieldOut:
    ids = [link.column_id for link in field.columns]
    rows = (
        db.execute(
            select(DbColumn, DbTable)
            .join(DbTable, DbTable.id == DbColumn.table_id)
            .where(DbColumn.id.in_(ids))
            .order_by(DbTable.schema, DbTable.name, DbColumn.position)
        ).all()
        if ids
        else []
    )
    columns = [
        FieldColumnOut(
            column_id=column.id,
            column=column.name,
            semantic_type=column.semantic_type,
            table_id=table.id,
            table=table.name,
            schema_name=table.schema,
            data_source_id=table.data_source_id,
            is_active=column.is_active and table.is_active,
        )
        for column, table in rows
    ]
    return FieldOut(
        id=field.id,
        name=field.name,
        type=field.type,
        description=field.description,
        columns=columns,
        created_at=field.created_at,
        updated_at=field.updated_at,
    )


def column_for_table(db: Session, field_id: uuid.UUID, table_id: uuid.UUID) -> str | None:
    """Maydonning shu jadvaldagi (faol) ustuni nomi; bo'lmasa None."""
    return db.scalar(
        select(DbColumn.name)
        .join(SemanticFieldColumn, SemanticFieldColumn.column_id == DbColumn.id)
        .where(
            SemanticFieldColumn.field_id == field_id,
            DbColumn.table_id == table_id,
            DbColumn.is_active.is_(True),
        )
        .limit(1)
    )
