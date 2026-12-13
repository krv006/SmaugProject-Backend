from typing import Annotated

from pydantic import BaseModel, EmailStr, StringConstraints

from app.users.schemas import FullName, Password, UserOut


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class TokenResponse(BaseModel):
    """Tokenlar httpOnly cookie'da ham o'rnatiladi. access_token body'da API mijozlari uchun."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class SetupStatus(BaseModel):
    needs_setup: bool


class SetupRequest(BaseModel):
    organization_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    email: EmailStr
    full_name: FullName
    password: Password
