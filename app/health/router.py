from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.auth.deps import DbSession
from app.core.config import settings

router = APIRouter(tags=["health"])

CheckState = Literal["ok", "error", "disabled"]


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    checks: dict[str, CheckState]


def _check_redis() -> CheckState:
    if not settings.REDIS_URL:
        return "disabled"
    try:
        import redis

        redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2).ping()
        return "ok"
    except Exception:
        return "error"


def _check_worker() -> CheckState:
    """REDIS_URL bo'lmasa vazifalar so'rov ichida bajariladi: worker kerak emas."""
    if not settings.REDIS_URL:
        return "disabled"
    try:
        from app.jobs.service import worker_count

        return "ok" if worker_count() > 0 else "error"
    except Exception:
        return "error"


@router.get(
    "/health",
    response_model=HealthOut,
    responses={503: {"model": HealthOut, "description": "Biror servis ishlamayapti"}},
)
def health(db: DbSession, response: Response) -> HealthOut:
    """Servis holati (DB, Redis, worker)."""
    checks: dict[str, CheckState] = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
    checks["redis"] = _check_redis()
    checks["worker"] = (
        _check_worker() if checks["redis"] == "ok" else "disabled" if checks["redis"] == "disabled" else "error"
    )

    healthy = all(v != "error" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status="ok" if healthy else "degraded", version=settings.VERSION, checks=checks)
