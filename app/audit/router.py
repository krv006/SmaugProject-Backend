import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select

from app.audit.models import AuditLog
from app.audit.schemas import AuditLogOut, AuditLogPage
from app.auth.deps import AdminUser, DbSession
from app.users.models import User

router = APIRouter(tags=["audit"])


def _utc(value: datetime) -> datetime:
    """Zonasiz vaqt UTC deb olinadi."""
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


@router.get("/audit-log", response_model=AuditLogPage)
def list_audit_log(
    admin: AdminUser,
    db: DbSession,
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditLogPage:
    # user_id'siz yozuvlar (noma'lum email bilan login urinishi) ham ko'rsatiladi
    conditions = [or_(User.org_id == admin.org_id, AuditLog.user_id.is_(None))]
    if user_id:
        conditions.append(AuditLog.user_id == user_id)
    if action:
        conditions.append(AuditLog.action == action)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if date_from:
        conditions.append(AuditLog.created_at >= _utc(date_from))
    if date_to:
        conditions.append(AuditLog.created_at <= _utc(date_to))

    total = db.scalar(select(func.count(AuditLog.id)).outerjoin(User, AuditLog.user_id == User.id).where(*conditions))
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, AuditLog.user_id == User.id)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .limit(limit)
        .offset(offset)
    )
    items = [
        AuditLogOut(
            id=log.id,
            created_at=log.created_at,
            user_id=log.user_id,
            user_email=email,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            details=log.details,
            ip=log.ip,
        )
        for log, email in rows
    ]
    return AuditLogPage(items=items, total=total or 0, limit=limit, offset=offset)
