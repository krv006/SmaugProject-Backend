"""Metadata bazasi: sinxron SQLAlchemy 2.0.

TZ bo'yicha sinxron drayverlar ishlatiladi, shuning uchun endpoint'lar `def` bilan yoziladi.
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _engine_kwargs(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 10}


# hide_parameters: DB xatolari logga tushganda parametr qiymatlari (parol hash, email) yozilmaydi
engine = create_engine(
    settings.DATABASE_URL, echo=settings.DB_ECHO, hide_parameters=True, **_engine_kwargs(settings.DATABASE_URL)
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
