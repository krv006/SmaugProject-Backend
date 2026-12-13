import os

# Sozlamalar import qilinishidan oldin test muhitini o'rnatamiz
os.environ.update(
    {
        "ENV": "test",
        "DATABASE_URL": "sqlite://",
        "REDIS_URL": "",
        "COOKIE_SECURE": "false",
        "SECRET_KEY": "test-secret-key-that-is-long-enough-123",
        "ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
    }
)

from collections.abc import Generator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.auth.rate_limit import MemoryLoginLimiter, login_limiter  # noqa: E402
from app.core import database  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.database import get_db  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/v1"
ADMIN_EMAIL = "admin@smaug.uz"
ADMIN_PASSWORD = "admin-password-123"


@pytest.fixture()
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def client(
    db_session_factory: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    # Vazifalar (REDIS_URL bo'sh: so'rov ichida bajariladi) ham test bazasiga yozadi
    monkeypatch.setattr(database, "SessionLocal", db_session_factory)
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path / "storage"))

    def _get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    assert isinstance(login_limiter, MemoryLoginLimiter)
    login_limiter._failures.clear()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def db(db_session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    session = db_session_factory()
    yield session
    session.close()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_token(client: TestClient) -> str:
    resp = client.post(
        f"{API}/setup",
        json={
            "organization_name": "Smaug LLC",
            "email": ADMIN_EMAIL,
            "full_name": "Bosh Admin",
            "password": ADMIN_PASSWORD,
        },
    )
    assert resp.status_code == 201, resp.text
    client.cookies.clear()  # testlarda tokenni header orqali aniq yuboramiz
    return resp.json()["access_token"]


def create_user(client: TestClient, admin_token: str, email: str, role: str, password: str = "user-password-123"):
    resp = client.post(
        f"{API}/users",
        json={"email": email, "full_name": email.split("@")[0], "password": password, "role": role},
        headers=auth_header(admin_token),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def login(client: TestClient, email: str, password: str) -> str:
    resp = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    client.cookies.clear()
    return resp.json()["access_token"]
