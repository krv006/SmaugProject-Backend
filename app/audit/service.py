import uuid
from enum import StrEnum
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.audit.models import AuditLog


class AuditAction(StrEnum):
    LOGIN_SUCCESS = "auth.login_success"
    LOGIN_FAILED = "auth.login_failed"
    LOGOUT = "auth.logout"
    SETUP_COMPLETED = "system.setup_completed"
    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_ROLE_CHANGED = "user.role_changed"
    USER_PASSWORD_RESET = "user.password_reset"
    USER_DEACTIVATED = "user.deactivated"
    GROUP_CREATED = "group.created"
    GROUP_UPDATED = "group.updated"
    GROUP_DELETED = "group.deleted"
    GROUP_MEMBER_ADDED = "group.member_added"
    GROUP_MEMBER_REMOVED = "group.member_removed"


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    # nginx orqasida haqiqiy IP X-Real-IP'da keladi
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip[:45]
    return request.client.host if request.client else None


def write_audit(
    db: Session,
    action: AuditAction,
    *,
    user_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | str | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    """Audit yozuvini sessiyaga qo'shadi. Commit chaqiruvchi tomonda qilinadi."""
    db.add(
        AuditLog(
            user_id=user_id,
            action=action.value,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=details or {},
            ip=client_ip(request),
        )
    )
