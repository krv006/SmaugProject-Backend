"""Worker bajaradigan vazifalar. Har biri o'z sessiyasini ochadi va Job holatini yangilaydi."""

import logging
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

import app.db.models  # noqa: F401 - worker jarayonida barcha modellar (FK) ro'yxatdan o'tishi uchun
from app.core import database
from app.datasources.drivers import classify_error, dispose_engine, get_engine
from app.datasources.models import DataSource, SyncStatus
from app.datasources.sync import scan_source, sync_schema
from app.db.base import utcnow
from app.files import storage
from app.files.importer import ColumnsMismatchError, mark_failed, run_import
from app.files.models import FileStatus, UploadedFile
from app.files.parse import FileParseError
from app.jobs.models import Job, JobStatus, JobType

log = logging.getLogger(__name__)


class JobFailedError(Exception):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


def _progress(db: Session, job: Job) -> Any:
    def update(value: int) -> None:
        job.progress = max(0, min(100, value))
        db.commit()

    return update


def run_job(job_id: str) -> None:
    db = database.SessionLocal()
    try:
        job = db.get(Job, uuid.UUID(job_id))
        if job is None:
            log.warning("Vazifa topilmadi: %s", job_id)
            return
        if job.status != JobStatus.QUEUED:
            return
        job.status = JobStatus.RUNNING
        job.started_at = utcnow()
        db.commit()
        try:
            result = _dispatch(db, job)
        except JobFailedError as exc:
            db.rollback()
            _fail(db, job, exc.message, exc.details)
        except Exception as exc:  # noqa: BLE001 - vazifa xatosi Job'ga yoziladi, worker to'xtamaydi
            log.exception("Vazifa xatosi: %s %s", job.type, job.id)
            db.rollback()
            _fail(db, job, f"Kutilmagan xato: {type(exc).__name__}", {})
        else:
            job.status = JobStatus.SUCCESS
            job.progress = 100
            job.result = result
            job.finished_at = utcnow()
            db.commit()
    finally:
        db.close()


def _fail(db: Session, job: Job, message: str, details: dict[str, Any]) -> None:
    job = db.merge(job)
    job.status = JobStatus.FAILED
    job.error = message
    job.result = {"details": details} if details else {}
    job.finished_at = utcnow()
    _on_failure(db, job, message)
    db.commit()


def _dispatch(db: Session, job: Job) -> dict[str, Any]:
    if job.type == JobType.SYNC:
        return _sync(db, job)
    if job.type == JobType.SCAN:
        return _scan(db, job)
    return _import(db, job)


def _source(db: Session, job: Job) -> DataSource:
    ds = db.get(DataSource, job.target_id)
    if ds is None:
        raise JobFailedError("Ma'lumot manbasi topilmadi")
    return ds


def _sync(db: Session, job: Job) -> dict[str, Any]:
    ds = _source(db, job)
    if ds.is_files:
        return {"skipped": True}
    ds.sync_status = SyncStatus.RUNNING
    db.commit()
    try:
        stats = sync_schema(db, ds, get_engine(ds), _progress(db, job))
    except Exception as exc:
        dispose_engine(ds.id)
        error = classify_error(exc)
        raise JobFailedError(error.message, {"reason": error.reason, "detail": error.detail}) from exc
    ds.sync_status = SyncStatus.OK
    ds.sync_error = None
    ds.last_synced_at = utcnow()
    db.commit()
    # Yangi jadvallar uchun darhol statistika va filtr qiymatlari (TZ: data browser)
    if job.params.get("scan_after", True):
        scan_source(db, ds, get_engine(ds))
        db.commit()
    return stats


def _scan(db: Session, job: Job) -> dict[str, Any]:
    ds = _source(db, job)
    if ds.is_files:
        return {"skipped": True}
    return scan_source(db, ds, get_engine(ds), _progress(db, job))


def _import(db: Session, job: Job) -> dict[str, Any]:
    uf = db.get(UploadedFile, job.target_id)
    if uf is None or uf.data_source_id is None:
        raise JobFailedError("Fayl topilmadi")
    files_source = db.get(DataSource, uf.data_source_id)
    assert files_source is not None
    mode = job.params.get("mode", "import")
    source_path = storage.resolve(job.params.get("source_path") or uf.storage_path)
    uf.status = FileStatus.IMPORTING
    db.commit()
    staged = source_path != storage.resolve(uf.storage_path)
    try:
        result = run_import(db, uf, files_source, mode=mode, source_path=source_path, progress=_progress(db, job))
    except ColumnsMismatchError as exc:
        _drop_staged(source_path, staged)
        raise JobFailedError(str(exc), {"missing": exc.missing, "extra": exc.extra}) from exc
    except FileParseError as exc:
        _drop_staged(source_path, staged)
        raise JobFailedError(str(exc)) from exc
    except Exception:
        _drop_staged(source_path, staged)
        raise
    if mode == "replace" and staged:
        # Yangi fayl asl fayl o'rnini egallaydi
        storage.resolve(uf.storage_path).unlink(missing_ok=True)
        uf.storage_path = storage.relative(source_path)
        uf.size_bytes = source_path.stat().st_size
    db.commit()
    return result


def _drop_staged(path: Path, staged: bool) -> None:
    """Replace/append uchun yuklangan, lekin import qilinmagan fayl o'chiriladi."""
    if staged:
        path.unlink(missing_ok=True)


def _on_failure(db: Session, job: Job, message: str) -> None:
    if job.type == JobType.SYNC:
        ds = db.get(DataSource, job.target_id)
        if ds is not None:
            ds.sync_status = SyncStatus.FAILED
            ds.sync_error = message
    elif job.type == JobType.IMPORT:
        uf = db.get(UploadedFile, job.target_id)
        if uf is not None:
            mark_failed(uf, message)
