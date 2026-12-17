import uuid

from fastapi import APIRouter, Request, status
from sqlalchemy import select

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AdminUser, AnalystUser, DbSession
from app.core.errors import conflict
from app.fields.models import SemanticField, SemanticFieldColumn
from app.fields.schemas import FieldCreate, FieldOut, FieldUpdate
from app.fields.service import get_field, invalid, load_columns, to_out
from app.users.models import User

router = APIRouter(prefix="/semantic-fields", tags=["semantic-fields"])


def _name_taken(db: DbSession, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> bool:
    query = select(SemanticField.id).where(SemanticField.org_id == org_id, SemanticField.name == name)
    if exclude is not None:
        query = query.where(SemanticField.id != exclude)
    return db.scalar(query.limit(1)) is not None


def _audit(db: DbSession, action: AuditAction, user: User, field: SemanticField, request: Request) -> None:
    write_audit(
        db,
        action,
        user_id=user.id,
        entity_type="semantic_field",
        entity_id=field.id,
        details={"name": field.name, "columns": len(field.columns)},
        request=request,
    )


@router.get("", response_model=list[FieldOut])
def list_fields(user: AnalystUser, db: DbSession) -> list[FieldOut]:
    """Maydonlar katalogi. Analyst ham o'qiydi: dashboard filtrini maydonga ulash uchun."""
    fields = db.scalars(select(SemanticField).where(SemanticField.org_id == user.org_id).order_by(SemanticField.name))
    return [to_out(db, f) for f in fields]


@router.post("", response_model=FieldOut, status_code=status.HTTP_201_CREATED)
def create_field(body: FieldCreate, request: Request, admin: AdminUser, db: DbSession) -> FieldOut:
    if _name_taken(db, admin.org_id, body.name):
        raise conflict("Bu nomdagi maydon bor")
    columns = load_columns(db, admin.org_id, body.column_ids, body.type)
    field = SemanticField(org_id=admin.org_id, name=body.name, type=body.type, description=body.description)
    field.columns = [SemanticFieldColumn(column_id=c.id) for c in columns]
    db.add(field)
    db.flush()
    _audit(db, AuditAction.SEMANTIC_FIELD_CREATED, admin, field, request)
    db.commit()
    return to_out(db, field)


@router.get("/{field_id}", response_model=FieldOut)
def read_field(field_id: uuid.UUID, user: AnalystUser, db: DbSession) -> FieldOut:
    return to_out(db, get_field(db, user.org_id, field_id))


@router.patch("/{field_id}", response_model=FieldOut)
def update_field(field_id: uuid.UUID, body: FieldUpdate, request: Request, admin: AdminUser, db: DbSession) -> FieldOut:
    field = get_field(db, admin.org_id, field_id)
    if body.name is not None and body.name != field.name:
        if _name_taken(db, admin.org_id, body.name, exclude=field.id):
            raise conflict("Bu nomdagi maydon bor")
        field.name = body.name
    if "description" in body.model_fields_set:
        field.description = body.description
    new_type = body.type or field.type
    column_ids = body.column_ids if body.column_ids is not None else [c.column_id for c in field.columns]
    if body.type is not None or body.column_ids is not None:
        columns = load_columns(db, admin.org_id, column_ids, new_type)
        field.type = new_type
        if body.column_ids is not None:
            keep = {c.id for c in columns}
            field.columns = [link for link in field.columns if link.column_id in keep]
            have = {link.column_id for link in field.columns}
            field.columns.extend(SemanticFieldColumn(column_id=c.id) for c in columns if c.id not in have)
    db.flush()
    _audit(db, AuditAction.SEMANTIC_FIELD_UPDATED, admin, field, request)
    db.commit()
    db.refresh(field)
    return to_out(db, field)


@router.delete("/{field_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_field(field_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    field = get_field(db, admin.org_id, field_id)
    from app.dashboards.service import dashboards_using_field

    used = dashboards_using_field(db, admin.org_id, field.id)
    if used:
        raise invalid("Maydon dashboard filtrlarida ishlatilmoqda", dashboards=used)
    _audit(db, AuditAction.SEMANTIC_FIELD_DELETED, admin, field, request)
    db.delete(field)
    db.commit()
