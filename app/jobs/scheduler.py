"""Rejalashtiruvchi: har soatda sxema sinxronizatsiyasi, kuniga bir marta skanerlash (TZ).

Ishga tushirish: python -m app.jobs.scheduler  (deploy'da `scheduler` konteyneri)
Bir nechta nusxa ishlasa ham har bir tekshiruvni faqat bittasi bajaradi (Redis qulfi).
"""

import logging
import signal
import time
import uuid
from datetime import UTC, datetime, timedelta
from types import FrameType

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401 - barcha modellar (FK) ro'yxatdan o'tishi uchun
from app.core import database
from app.core.config import settings
from app.core.logs import setup_logging
from app.datasources.models import DataSource, SourceEngine
from app.db.base import utcnow
from app.jobs.models import Job, JobType
from app.jobs.service import active_job, create_job, enqueue, redis_connection

log = logging.getLogger("app.scheduler")

TICK_SECONDS = 60
LOCK_KEY = "smaug:scheduler:lock"

_running = True


def _stop(_signum: int, _frame: FrameType | None) -> None:
    global _running
    _running = False


def _older(value: datetime | None, than: datetime) -> bool:
    """None: hali bajarilmagan. Zonasiz vaqt (SQLite) UTC deb olinadi."""
    if value is None:
        return True
    return (value if value.tzinfo else value.replace(tzinfo=UTC)) < than


def _recent_job(db: Session, job_type: JobType, target_id: uuid.UUID, since: datetime) -> bool:
    query = select(Job.id).where(Job.type == job_type, Job.target_id == target_id, Job.created_at >= since)
    return db.scalar(query.limit(1)) is not None


def tick() -> int:
    """Muddati kelgan sync/scan vazifalarini navbatga qo'yadi. Qo'yilganlar soni."""
    now = utcnow()
    sync_before = now - timedelta(minutes=settings.SYNC_INTERVAL_MINUTES)
    scan_before = now - timedelta(hours=settings.SCAN_INTERVAL_HOURS)
    queued: list[uuid.UUID] = []
    db = database.SessionLocal()
    try:
        sources = db.scalars(select(DataSource).where(DataSource.engine != SourceEngine.FILES)).all()
        for ds in sources:
            # Oxirgi urinish vaqti bo'yicha: xato bergan manba har daqiqada emas, interval bo'yicha qayta uriniladi
            due = [
                (
                    JobType.SYNC,
                    _older(ds.last_synced_at, sync_before) and not _recent_job(db, JobType.SYNC, ds.id, sync_before),
                ),
                (
                    JobType.SCAN,
                    ds.last_scanned_at is not None
                    and _older(ds.last_scanned_at, scan_before)
                    and not _recent_job(db, JobType.SCAN, ds.id, scan_before),
                ),
            ]
            for job_type, is_due in due:
                if is_due and active_job(db, job_type, ds.id) is None:
                    # Soatlik sync skanerlashsiz: skanerlash kuniga bir marta alohida
                    params = {"scan_after": ds.last_scanned_at is None} if job_type == JobType.SYNC else {}
                    job = create_job(
                        db, org_id=ds.org_id, type=job_type, target_id=ds.id, created_by=None, params=params
                    )
                    queued.append(job.id)
        db.commit()
    finally:
        db.close()
    for job_id in queued:
        enqueue(job_id)
    return len(queued)


def main() -> None:
    setup_logging(settings.LOG_LEVEL)
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    redis = redis_connection() if settings.REDIS_URL else None
    log.info("Scheduler ishga tushdi")
    while _running:
        try:
            if redis is None or redis.set(LOCK_KEY, "1", nx=True, ex=TICK_SECONDS - 5):
                count = tick()
                if count:
                    log.info("Navbatga qo'yildi: %s ta vazifa", count)
        except Exception:  # noqa: BLE001 - bitta xato scheduler'ni to'xtatmaydi
            log.exception("Scheduler xatosi")
        for _ in range(TICK_SECONDS):
            if not _running:
                break
            time.sleep(1)
    log.info("Scheduler to'xtadi")


if __name__ == "__main__":
    main()
