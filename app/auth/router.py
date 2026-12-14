from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select

from app.audit.service import AuditAction, client_ip, write_audit
from app.auth.deps import ACCESS_COOKIE, REFRESH_COOKIE, CurrentUser, DbSession, user_from_token
from app.auth.rate_limit import limiter_key, login_limiter
from app.auth.schemas import LoginRequest, SetupRequest, SetupStatus, TokenResponse
from app.core.config import settings
from app.core.errors import AppError, ErrorCode
from app.core.security import create_token, hash_password, needs_rehash, verify_password
from app.users.models import Organization, Role, User
from app.users.schemas import MeUpdate, UserOut
from app.users.service import create_user, get_user_by_email

router = APIRouter(tags=["auth"])

_REFRESH_PATH = f"{settings.API_PREFIX}/auth"
# Mavjud bo'lmagan foydalanuvchi uchun ham hash tekshiriladi (timing hujumidan himoya)
_DUMMY_HASH = hash_password("dummy-password-for-timing")


def _cookie_options() -> dict[str, Any]:
    return {"httponly": True, "secure": settings.COOKIE_SECURE, "samesite": settings.COOKIE_SAMESITE}


def _partition_last_cookie(response: Response) -> None:
    """SameSite=None (frontend boshqa saytda) bo'lsa cookie Partitioned (CHIPS) qilinadi: brauzer third-party
    cookie'larni bloklaganda ham saqlaydi, lekin faqat shu frontend sahifasi uchun. Python 3.14 gacha
    `http.cookies` bu atributni bilmaydi, shuning uchun sarlavhaga qo'lda qo'shiladi."""
    if settings.COOKIE_SAMESITE != "none":
        return
    name, value = response.raw_headers[-1]
    if name == b"set-cookie" and b"partitioned" not in value.lower():
        response.raw_headers[-1] = (name, value + b"; Partitioned")


def _set_cookie(response: Response, key: str, value: str, *, max_age: int, path: str) -> None:
    response.set_cookie(key, value, max_age=max_age, path=path, **_cookie_options())
    _partition_last_cookie(response)


def _set_auth_cookies(response: Response, user: User) -> str:
    access = create_token(user.id, "access", user.token_version)
    refresh = create_token(user.id, "refresh", user.token_version)
    _set_cookie(response, ACCESS_COOKIE, access, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, path="/")
    _set_cookie(
        response, REFRESH_COOKIE, refresh, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400, path=_REFRESH_PATH
    )
    return access


def _token_response(response: Response, user: User) -> TokenResponse:
    access = _set_auth_cookies(response, user)
    return TokenResponse(
        access_token=access,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.get("/setup/status", response_model=SetupStatus)
def setup_status(db: DbSession) -> SetupStatus:
    """Birinchi ochilishda frontend setup sahifasini ko'rsatishi kerakmi."""
    has_users = db.scalar(select(func.count()).select_from(User)) or 0
    return SetupStatus(needs_setup=has_users == 0)


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def setup(body: SetupRequest, request: Request, response: Response, db: DbSession) -> TokenResponse:
    """Tashkilot va birinchi Admin'ni yaratadi. Faqat tizimda hech qanday foydalanuvchi bo'lmaganda ishlaydi."""
    if (db.scalar(select(func.count()).select_from(User)) or 0) > 0:
        raise AppError(ErrorCode.FORBIDDEN, "Tizim allaqachon sozlangan", status.HTTP_403_FORBIDDEN)
    org = Organization(name=body.organization_name, settings={})
    db.add(org)
    db.flush()
    admin = create_user(
        db, org_id=org.id, email=body.email, full_name=body.full_name, password=body.password, role=Role.ADMIN
    )
    admin.last_login_at = datetime.now(UTC)
    write_audit(
        db, AuditAction.SETUP_COMPLETED, user_id=admin.id, entity_type="organization", entity_id=org.id, request=request
    )
    db.commit()
    return _token_response(response, admin)


@router.post("/auth/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> TokenResponse:
    key = limiter_key(client_ip(request), body.email)
    retry_after = login_limiter.is_blocked(key)
    if retry_after:
        raise AppError(
            ErrorCode.RATE_LIMITED,
            f"Juda ko'p urinish. {retry_after // 60 + 1} daqiqadan keyin qayta urining",
            status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
        )

    user = get_user_by_email(db, body.email)
    password_ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok or not user.is_active:
        login_limiter.register_failure(key)
        write_audit(
            db,
            AuditAction.LOGIN_FAILED,
            user_id=user.id if user else None,
            details={"email": body.email.lower()},
            request=request,
        )
        db.commit()
        raise AppError(ErrorCode.AUTH_INVALID, "Email yoki parol noto'g'ri", status.HTTP_401_UNAUTHORIZED)

    login_limiter.reset(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.last_login_at = datetime.now(UTC)
    write_audit(db, AuditAction.LOGIN_SUCCESS, user_id=user.id, request=request)
    db.commit()
    return _token_response(response, user)


@router.post("/auth/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, db: DbSession) -> TokenResponse:
    user = user_from_token(db, request.cookies.get(REFRESH_COOKIE), "refresh")
    return _token_response(response, user)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, user: CurrentUser, db: DbSession) -> Response:
    # token_version oshirilsa, shu foydalanuvchining barcha tokenlari bekor bo'ladi
    user.token_version += 1
    write_audit(db, AuditAction.LOGOUT, user_id=user.id, request=request)
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, _REFRESH_PATH)):
        response.delete_cookie(name, path=path, **_cookie_options())
        _partition_last_cookie(response)
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: MeUpdate, user: CurrentUser, db: DbSession) -> User:
    for field, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    return user
