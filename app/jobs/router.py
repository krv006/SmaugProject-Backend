import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.auth.deps import CurrentUser, DbSession
from app.core.errors import not_found
from app.jobs.models import Job, JobStatus, JobType
from app.users.models import Role

router = APIRouter(tags=["jobs"])


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: JobType
    target_id: uuid.UUID
    status: JobStatus
    progress: int
    result: dict[str, Any]
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


@router.get("/jobs/{job_id}", response_model=JobOut)
def read_job(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Job:
    """Background vazifa holati. Vazifa egasi yoki Admin ko'radi."""
    job = db.get(Job, job_id)
    if job is None or job.org_id != user.org_id or (user.role != Role.ADMIN and job.created_by != user.id):
        raise not_found("Vazifa")
    return job
