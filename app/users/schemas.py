import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.core.config import settings
from app.users.models import Locale, Role


def _check_password(value: str) -> str:
    if len(value) < settings.PASSWORD_MIN_LENGTH:
        raise ValueError(f"Parol kamida {settings.PASSWORD_MIN_LENGTH} belgidan iborat bo'lishi kerak")
    return value


Password = Annotated[str, Field(max_length=128), AfterValidator(_check_password)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class UserCreate(BaseModel):
    email: EmailStr
    full_name: FullName
    password: Password
    role: Role = Role.VIEWER
    locale: Locale = Locale.UZ


class UserUpdate(BaseModel):
    full_name: FullName | None = None
    role: Role | None = None
    locale: Locale | None = None
    is_active: bool | None = None
    # Admin parolni tiklashi uchun (email orqali tiklash MVP'dan keyin)
    password: Password | None = None


class MeUpdate(BaseModel):
    full_name: FullName | None = None
    locale: Locale | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    locale: Locale
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class GroupCreate(BaseModel):
    name: GroupName


class GroupUpdate(BaseModel):
    name: GroupName


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime


class GroupDetail(GroupOut):
    members: list[UserOut]


class GroupMemberAdd(BaseModel):
    user_id: uuid.UUID
