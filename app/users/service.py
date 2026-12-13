import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.collections.models import Collection
from app.core.errors import AppError, ErrorCode, conflict, not_found
from app.core.security import hash_password
from app.users.models import Group, GroupMember, Locale, Role, User


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def get_user(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or user.org_id != org_id:
        raise not_found("Foydalanuvchi")
    return user


def create_user(
    db: Session,
    *,
    org_id: uuid.UUID,
    email: str,
    full_name: str,
    password: str,
    role: Role,
    locale: Locale = Locale.UZ,
) -> User:
    if get_user_by_email(db, email) is not None:
        raise conflict("Bu email bilan foydalanuvchi allaqachon mavjud")
    user = User(
        org_id=org_id,
        email=normalize_email(email),
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
        locale=locale,
    )
    db.add(user)
    db.flush()
    # Har bir foydalanuvchida shaxsiy kolleksiya bor
    db.add(Collection(org_id=org_id, name=full_name, owner_id=user.id, is_personal=True))
    return user


def active_admin_count(db: Session, org_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.org_id == org_id, User.role == Role.ADMIN, User.is_active.is_(True))
        )
        or 0
    )


def ensure_not_last_admin(db: Session, user: User) -> None:
    """Oxirgi faol Admin'ni o'chirish yoki rolini tushirish taqiqlanadi."""
    if user.role == Role.ADMIN and user.is_active and active_admin_count(db, user.org_id) <= 1:
        raise AppError(ErrorCode.CONFLICT, "Tizimda kamida bitta faol Admin qolishi kerak", 409)


def get_group(db: Session, org_id: uuid.UUID, group_id: uuid.UUID) -> Group:
    group = db.get(Group, group_id)
    if group is None or group.org_id != org_id:
        raise not_found("Guruh")
    return group


def group_name_taken(db: Session, org_id: uuid.UUID, name: str, exclude_id: uuid.UUID | None = None) -> bool:
    query = select(Group.id).where(Group.org_id == org_id, func.lower(Group.name) == name.lower())
    if exclude_id is not None:
        query = query.where(Group.id != exclude_id)
    return db.scalar(query) is not None


def get_membership(db: Session, group_id: uuid.UUID, user_id: uuid.UUID) -> GroupMember | None:
    return db.scalar(select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.user_id == user_id))
