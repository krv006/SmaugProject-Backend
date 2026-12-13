import uuid

from fastapi import APIRouter, Request, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AdminUser, DbSession
from app.core.errors import AppError, ErrorCode, conflict, not_found
from app.core.security import hash_password
from app.users.models import Group, GroupMember, Role, User
from app.users.schemas import (
    GroupCreate,
    GroupDetail,
    GroupMemberAdd,
    GroupOut,
    GroupUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.users.service import (
    create_user,
    ensure_not_last_admin,
    get_group,
    get_membership,
    get_user,
    group_name_taken,
)

router = APIRouter()

# ---------------------------------------------------------------- Foydalanuvchilar


@router.get("/users", response_model=list[UserOut], tags=["users"])
def list_users(admin: AdminUser, db: DbSession, include_inactive: bool = False) -> list[User]:
    query = select(User).where(User.org_id == admin.org_id).order_by(User.created_at)
    if not include_inactive:
        query = query.where(User.is_active.is_(True))
    return list(db.scalars(query))


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED, tags=["users"])
def add_user(body: UserCreate, request: Request, admin: AdminUser, db: DbSession) -> User:
    user = create_user(
        db,
        org_id=admin.org_id,
        email=body.email,
        full_name=body.full_name,
        password=body.password,
        role=body.role,
        locale=body.locale,
    )
    write_audit(
        db,
        AuditAction.USER_CREATED,
        user_id=admin.id,
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "role": user.role.value},
        request=request,
    )
    db.commit()
    return user


@router.get("/users/{user_id}", response_model=UserOut, tags=["users"])
def read_user(user_id: uuid.UUID, admin: AdminUser, db: DbSession) -> User:
    return get_user(db, admin.org_id, user_id)


@router.patch("/users/{user_id}", response_model=UserOut, tags=["users"])
def edit_user(user_id: uuid.UUID, body: UserUpdate, request: Request, admin: AdminUser, db: DbSession) -> User:
    user = get_user(db, admin.org_id, user_id)
    data = body.model_dump(exclude_unset=True, exclude_none=True)

    losing_admin = ("role" in data and data["role"] != Role.ADMIN) or data.get("is_active") is False
    if losing_admin:
        ensure_not_last_admin(db, user)

    if "role" in data and data["role"] != user.role:
        write_audit(
            db,
            AuditAction.USER_ROLE_CHANGED,
            user_id=admin.id,
            entity_type="user",
            entity_id=user.id,
            details={"from": user.role.value, "to": data["role"].value},
            request=request,
        )
        user.token_version += 1  # yangi rol bilan qayta kirish talab qilinadi

    if "password" in data:
        user.password_hash = hash_password(data.pop("password"))
        user.token_version += 1
        write_audit(
            db,
            AuditAction.USER_PASSWORD_RESET,
            user_id=admin.id,
            entity_type="user",
            entity_id=user.id,
            request=request,
        )

    if data.get("is_active") is False and user.is_active:
        user.token_version += 1

    changed = {k: (v.value if hasattr(v, "value") else v) for k, v in data.items()}
    for field, value in data.items():
        setattr(user, field, value)
    if changed:
        write_audit(
            db,
            AuditAction.USER_UPDATED,
            user_id=admin.id,
            entity_type="user",
            entity_id=user.id,
            details=changed,
            request=request,
        )
    db.commit()
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["users"])
def deactivate_user(user_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    """Foydalanuvchini o'chirmaydi, faolsizlantiradi: audit log va kontent bog'lanishlari saqlanadi."""
    user = get_user(db, admin.org_id, user_id)
    if user.id == admin.id:
        raise AppError(ErrorCode.CONFLICT, "O'zingizni o'chira olmaysiz", status.HTTP_409_CONFLICT)
    ensure_not_last_admin(db, user)
    user.is_active = False
    user.token_version += 1
    write_audit(
        db, AuditAction.USER_DEACTIVATED, user_id=admin.id, entity_type="user", entity_id=user.id, request=request
    )
    db.commit()


# ---------------------------------------------------------------- Guruhlar


@router.get("/groups", response_model=list[GroupOut], tags=["groups"])
def list_groups(admin: AdminUser, db: DbSession) -> list[Group]:
    return list(db.scalars(select(Group).where(Group.org_id == admin.org_id).order_by(Group.name)))


@router.post("/groups", response_model=GroupOut, status_code=status.HTTP_201_CREATED, tags=["groups"])
def add_group(body: GroupCreate, request: Request, admin: AdminUser, db: DbSession) -> Group:
    if group_name_taken(db, admin.org_id, body.name):
        raise conflict("Bu nomdagi guruh allaqachon mavjud")
    group = Group(org_id=admin.org_id, name=body.name)
    db.add(group)
    db.flush()
    write_audit(
        db,
        AuditAction.GROUP_CREATED,
        user_id=admin.id,
        entity_type="group",
        entity_id=group.id,
        details={"name": group.name},
        request=request,
    )
    db.commit()
    return group


@router.get("/groups/{group_id}", response_model=GroupDetail, tags=["groups"])
def read_group(group_id: uuid.UUID, admin: AdminUser, db: DbSession) -> Group:
    group = db.scalar(select(Group).options(selectinload(Group.members)).where(Group.id == group_id))
    if group is None or group.org_id != admin.org_id:
        raise not_found("Guruh")
    return group


@router.patch("/groups/{group_id}", response_model=GroupOut, tags=["groups"])
def edit_group(group_id: uuid.UUID, body: GroupUpdate, request: Request, admin: AdminUser, db: DbSession) -> Group:
    group = get_group(db, admin.org_id, group_id)
    if group_name_taken(db, admin.org_id, body.name, exclude_id=group.id):
        raise conflict("Bu nomdagi guruh allaqachon mavjud")
    write_audit(
        db,
        AuditAction.GROUP_UPDATED,
        user_id=admin.id,
        entity_type="group",
        entity_id=group.id,
        details={"from": group.name, "to": body.name},
        request=request,
    )
    group.name = body.name
    db.commit()
    return group


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["groups"])
def remove_group(group_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    group = get_group(db, admin.org_id, group_id)
    write_audit(
        db,
        AuditAction.GROUP_DELETED,
        user_id=admin.id,
        entity_type="group",
        entity_id=group.id,
        details={"name": group.name},
        request=request,
    )
    db.delete(group)
    db.commit()


@router.post("/groups/{group_id}/members", status_code=status.HTTP_204_NO_CONTENT, tags=["groups"])
def add_member(group_id: uuid.UUID, body: GroupMemberAdd, request: Request, admin: AdminUser, db: DbSession) -> None:
    group = get_group(db, admin.org_id, group_id)
    user = get_user(db, admin.org_id, body.user_id)
    if get_membership(db, group.id, user.id) is not None:
        raise conflict("Foydalanuvchi allaqachon guruhda")
    db.add(GroupMember(group_id=group.id, user_id=user.id))
    write_audit(
        db,
        AuditAction.GROUP_MEMBER_ADDED,
        user_id=admin.id,
        entity_type="group",
        entity_id=group.id,
        details={"user_id": str(user.id)},
        request=request,
    )
    db.commit()


@router.delete("/groups/{group_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["groups"])
def remove_member(group_id: uuid.UUID, user_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    group = get_group(db, admin.org_id, group_id)
    membership = get_membership(db, group.id, user_id)
    if membership is None:
        raise not_found("Guruh a'zoligi")
    db.delete(membership)
    write_audit(
        db,
        AuditAction.GROUP_MEMBER_REMOVED,
        user_id=admin.id,
        entity_type="group",
        entity_id=group.id,
        details={"user_id": str(user_id)},
        request=request,
    )
    db.commit()
