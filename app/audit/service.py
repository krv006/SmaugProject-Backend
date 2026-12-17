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
    DATASOURCE_CREATED = "datasource.created"
    DATASOURCE_UPDATED = "datasource.updated"
    DATASOURCE_DELETED = "datasource.deleted"
    DATASOURCE_PERMISSIONS_CHANGED = "datasource.permissions_changed"
    DATASOURCE_SYNC_REQUESTED = "datasource.sync_requested"
    FILE_UPLOADED = "file.uploaded"
    FILE_IMPORT_REQUESTED = "file.import_requested"
    FILE_REPLACED = "file.replaced"
    FILE_APPENDED = "file.appended"
    FILE_DELETED = "file.deleted"
    QUESTION_CREATED = "question.created"
    QUESTION_UPDATED = "question.updated"
    QUESTION_DELETED = "question.deleted"
    QUESTION_EXPORTED = "question.exported"
    COLLECTION_CREATED = "collection.created"
    COLLECTION_UPDATED = "collection.updated"
    COLLECTION_DELETED = "collection.deleted"
    COLLECTION_PERMISSIONS_CHANGED = "collection.permissions_changed"
    DASHBOARD_CREATED = "dashboard.created"
    DASHBOARD_UPDATED = "dashboard.updated"
    DASHBOARD_DELETED = "dashboard.deleted"
    SEMANTIC_FIELD_CREATED = "semantic_field.created"
    SEMANTIC_FIELD_UPDATED = "semantic_field.updated"
    SEMANTIC_FIELD_DELETED = "semantic_field.deleted"


def client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    # Mijoz header'lariga ishonilmaydi: ularni istalgan kishi yozishi mumkin. Proksi orqasida uvicorn
    # X-Forwarded-For'ni faqat FORWARDED_ALLOW_IPS dagi ishonchli manzillardan qabul qiladi.
    return request.client.host[:45] if request.client else None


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
