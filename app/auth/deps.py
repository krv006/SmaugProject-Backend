"""Joriy foydalanuvchini aniqlash va rolni tekshirish.

Token avval httpOnly cookie'dan, bo'lmasa `Authorization: Bearer` header'dan olinadi
(Swagger va API mijozlari uchun).
"""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError, ErrorCode, forbidden
from app.core.security import decode_token
from app.users.models import Role, User

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def _unauthorized(message: str = "Avtorizatsiya talab qilinadi") -> AppError:
    return AppError(
        ErrorCode.AUTH_INVALID, message, status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"}
    )


def user_from_token(db: Session, token: str | None, token_type: str) -> User:
    if not token:
        raise _unauthorized()
    payload = decode_token(token, token_type)  # type: ignore[arg-type]
    if payload is None:
        raise _unauthorized("Token yaroqsiz yoki muddati o'tgan")
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError as exc:
        raise _unauthorized("Token yaroqsiz") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != payload["ver"]:
        raise _unauthorized("Token yaroqsiz yoki bekor qilingan")
    return user


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    token = request.cookies.get(ACCESS_COOKIE) or (credentials.credentials if credentials else None)
    user = user_from_token(db, token, "access")
    request.state.user_id = str(user.id)  # so'rov logi uchun
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise forbidden()
        return user

    return checker


AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
AnalystUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.ANALYST))]
