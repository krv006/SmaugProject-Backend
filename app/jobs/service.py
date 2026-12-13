"""Background vazifalar: Job yozuvi + RQ navbati.

REDIS_URL bo'lsa, vazifa RQ worker'ga beriladi (deploy'da `worker` konteyneri). Bo'lmasa (lokal ishlab
chiqish va testlar), vazifa so'rovning o'zida bajariladi: natija baribir /jobs/{id} orqali o'qiladi.
"""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.jobs.models import Job, JobStatus, JobType

log = logging.getLogger(__name__)

QUEUE_NAME = "default"
JOB_TIMEOUT_SECONDS = 3600
TASK_PATH = "app.jobs.tasks.run_job"


def create_job(
    db: Session,
    *,
    org_id: uuid.UUID,
    type: JobType,
    target_id: uuid.UUID,
    created_by: uuid.UUID | None,
    params: dict[str, Any] | None = None,
) -> Job:
    job = Job(org_id=org_id, type=type, target_id=target_id, created_by=created_by, params=params or {})
    db.add(job)
    db.flush()
    return job


def active_job(db: Session, type: JobType, target_id: uuid.UUID) -> Job | None:
    return db.scalar(
        select(Job)
        .where(Job.type == type, Job.target_id == target_id, Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
        .order_by(Job.created_at.desc())
        .limit(1)
    )


def redis_connection() -> Any:
    import redis

    return redis.Redis.from_url(settings.REDIS_URL or "")


def enqueue(job_id: uuid.UUID) -> None:
    """Commit'dan keyin chaqiriladi: worker yozuvni bazadan o'qiydi."""
    if not settings.REDIS_URL:
        from app.jobs.tasks import run_job

        run_job(str(job_id))
        return
    from rq import Queue

    Queue(QUEUE_NAME, connection=redis_connection()).enqueue(
        TASK_PATH, str(job_id), job_timeout=JOB_TIMEOUT_SECONDS, job_id=str(job_id)
    )


def worker_count() -> int:
    from rq import Worker

    return Worker.count(connection=redis_connection())
