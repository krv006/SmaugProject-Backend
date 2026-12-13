import codecs
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Query, Request, UploadFile, status
from sqlalchemy import select

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AnalystUser, DbSession
from app.core.config import settings
from app.core.errors import AppError, ErrorCode, conflict, forbidden, not_found
from app.datasources.models import DataSource, DbTable
from app.datasources.schemas import JobAccepted
from app.datasources.service import get_files_source
from app.db.base import utcnow
from app.files import storage
from app.files.models import FileStatus, FileType, UploadedFile
from app.files.parse import (
    FileParseError,
    ReadOptions,
    check_signature,
    detect_file_type,
    inspect_file,
    snake_case,
)
from app.files.schemas import FileOut, ImportAccepted, ImportJob, ImportRequest, InspectColumn, InspectOut
from app.jobs.models import JobType
from app.jobs.service import active_job, create_job, enqueue
from app.users.models import Role, User

router = APIRouter(tags=["files"])

_CHUNK = 1024 * 1024
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _parse_error(exc: Exception) -> AppError:
    return AppError(ErrorCode.FILE_PARSE_ERROR, str(exc), status.HTTP_422_UNPROCESSABLE_CONTENT)


def _get_file(db: DbSession, user: User, file_id: uuid.UUID) -> UploadedFile:
    uf = db.get(UploadedFile, file_id)
    if uf is None or uf.org_id != user.org_id:
        raise not_found("Fayl")
    return uf


def _ensure_owner(user: User, uf: UploadedFile) -> None:
    """O'zgartirish: faylni yuklagan foydalanuvchi yoki Admin."""
    if user.role != Role.ADMIN and uf.uploaded_by != user.id:
        raise forbidden("Faylni faqat uni yuklagan foydalanuvchi yoki Admin o'zgartira oladi")


def _clean_filename(name: str | None) -> str:
    base = Path((name or "").replace("\\", "/")).name
    base = _CONTROL_CHARS.sub("", base).strip()
    return base[:255] or "file"


def _save_upload(upload: UploadFile, target: Path) -> int:
    """Faylni bo'laklab yozadi; limitdan oshsa o'chirib, FILE_TOO_LARGE qaytaradi."""
    limit = settings.FILE_MAX_MB * 1024 * 1024
    target.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := upload.file.read(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise AppError(
                        ErrorCode.FILE_TOO_LARGE,
                        f"Fayl hajmi {settings.FILE_MAX_MB} MB dan oshmasligi kerak",
                        status.HTTP_413_CONTENT_TOO_LARGE,
                    )
                out.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    if size == 0:
        target.unlink(missing_ok=True)
        raise AppError(ErrorCode.FILE_PARSE_ERROR, "Fayl bo'sh", status.HTTP_422_UNPROCESSABLE_CONTENT)
    return size


def _file_type_of(upload: UploadFile) -> tuple[FileType, str]:
    name = _clean_filename(upload.filename)
    file_type = detect_file_type(name)
    if file_type is None:
        raise AppError(
            ErrorCode.FILE_PARSE_ERROR,
            "Faqat .csv, .tsv, .xlsx, .xls fayllar qabul qilinadi",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return file_type, name


# ---------------------------------------------------------------- Yuklash va ko'rish


@router.post("/files/upload", response_model=FileOut, status_code=status.HTTP_201_CREATED)
def upload_file(
    request: Request, user: AnalystUser, db: DbSession, file: Annotated[UploadFile, File()]
) -> UploadedFile:
    """Faylni yuklaydi (hali import qilinmaydi). Javobdagi id - upload_id."""
    file_type, name = _file_type_of(file)
    file_id = uuid.uuid4()
    target = storage.upload_dir(file_id) / f"original.{file_type.value}"
    try:
        size = _save_upload(file, target)
        check_signature(target, file_type)
    except FileParseError as exc:
        storage.remove_file_data(file_id)
        raise _parse_error(exc) from exc
    except AppError:
        storage.remove_file_data(file_id)
        raise

    files_source = get_files_source(db, user.org_id)
    uf = UploadedFile(
        id=file_id,
        org_id=user.org_id,
        data_source_id=files_source.id,
        original_name=name,
        storage_path=storage.relative(target),
        size_bytes=size,
        file_type=file_type,
        uploaded_by=user.id,
        import_options={},
        warnings=[],
    )
    db.add(uf)
    write_audit(
        db,
        AuditAction.FILE_UPLOADED,
        user_id=user.id,
        entity_type="file",
        entity_id=uf.id,
        details={"name": name, "size_bytes": size, "file_type": file_type.value},
        request=request,
    )
    db.commit()
    return uf


@router.get("/files", response_model=list[FileOut])
def list_files(user: AnalystUser, db: DbSession) -> list[UploadedFile]:
    return list(
        db.scalars(
            select(UploadedFile).where(UploadedFile.org_id == user.org_id).order_by(UploadedFile.created_at.desc())
        )
    )


@router.get("/files/{file_id}", response_model=FileOut)
def read_file(file_id: uuid.UUID, user: AnalystUser, db: DbSession) -> UploadedFile:
    return _get_file(db, user, file_id)


def _check_encoding(encoding: str | None) -> None:
    if encoding:
        try:
            codecs.lookup(encoding)
        except LookupError as exc:
            raise AppError(ErrorCode.VALIDATION_ERROR, f"Noma'lum kodirovka: {encoding}") from exc


@router.get("/files/{file_id}/inspect", response_model=InspectOut)
def inspect_upload(
    file_id: uuid.UUID,
    user: AnalystUser,
    db: DbSession,
    sheet: str | None = None,
    header_row: Annotated[int, Query(ge=0, le=1000)] = 1,
    skip_rows: Annotated[int, Query(ge=0, le=100_000)] = 0,
    delimiter: Annotated[str | None, Query(pattern=r"^(,|;|\t|\|)$")] = None,
    encoding: Annotated[str | None, Query(max_length=40)] = None,
) -> InspectOut:
    """Varaqlar ro'yxati, birinchi 100 qator va aniqlangan ustun turlari."""
    uf = _get_file(db, user, file_id)
    _check_encoding(encoding)
    options = ReadOptions(
        sheet=sheet, header_row=header_row, skip_rows=skip_rows, delimiter=delimiter, encoding=encoding
    )
    try:
        info = inspect_file(storage.resolve(uf.storage_path), uf.file_type, options)
    except FileParseError as exc:
        raise _parse_error(exc) from exc
    return InspectOut(
        file_id=uf.id,
        file_type=uf.file_type,
        sheets=info.sheets,
        sheet=info.sheet,
        encoding=info.encoding,
        delimiter=info.delimiter,
        header_row=header_row,
        skip_rows=skip_rows,
        columns=[InspectColumn(**vars(c)) for c in info.columns],
        rows=info.rows,
    )


# ---------------------------------------------------------------- Import


def _taken_table_names(db: DbSession, files_source: DataSource) -> set[str]:
    tables = db.scalars(select(DbTable.name).where(DbTable.data_source_id == files_source.id))
    pending = db.scalars(
        select(UploadedFile.table_name).where(
            UploadedFile.data_source_id == files_source.id, UploadedFile.table_name.is_not(None)
        )
    )
    return set(tables) | {n for n in pending if n}


def _unique_name(base: str, taken: set[str]) -> str:
    name, n = base, 2
    while name in taken:
        name = f"{base[:58]}_{n}"
        n += 1
    taken.add(name)
    return name


def _link_copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


@router.post("/files/{file_id}/import", response_model=ImportAccepted, status_code=status.HTTP_202_ACCEPTED)
def import_file(
    file_id: uuid.UUID, body: ImportRequest, request: Request, user: AnalystUser, db: DbSession
) -> ImportAccepted:
    """Sozlamalar bilan import. Har bir varaq alohida jadval va alohida vazifa bo'ladi."""
    uf = _get_file(db, user, file_id)
    _ensure_owner(user, uf)
    if uf.table_id is not None or uf.status in (FileStatus.IMPORTING, FileStatus.READY):
        raise conflict("Fayl allaqachon import qilingan; yangilash uchun replace yoki append ishlating")
    if active_job(db, JobType.IMPORT, uf.id):
        raise conflict("Bu fayl import qilinmoqda")
    _check_encoding(body.encoding)
    sheet_names = [s.sheet for s in body.sheets]
    if len(set(sheet_names)) != len(sheet_names):
        raise AppError(ErrorCode.VALIDATION_ERROR, "Har bir varaq bir marta tanlanadi")
    if uf.file_type in (FileType.CSV, FileType.TSV) and len(body.sheets) > 1:
        raise AppError(ErrorCode.VALIDATION_ERROR, "CSV faylda bitta jadval bo'ladi")

    source_path = storage.resolve(uf.storage_path)
    files_source = get_files_source(db, user.org_id)
    taken = _taken_table_names(db, files_source)
    stem = snake_case(Path(uf.original_name).stem) or "file"
    targets: list[tuple[UploadedFile, Any]] = []

    for position, sheet in enumerate(body.sheets):
        options = ReadOptions(
            sheet=sheet.sheet,
            header_row=sheet.header_row,
            skip_rows=sheet.skip_rows,
            delimiter=body.delimiter,
            encoding=body.encoding,
        )
        try:
            info = inspect_file(source_path, uf.file_type, options)
        except FileParseError as exc:
            raise _parse_error(exc) from exc
        if sheet.columns is None:
            columns = [
                {"index": c.index, "name": c.name, "type": c.type.value, "date_format": c.date_format, "skip": False}
                for c in info.columns
            ]
        else:
            width = len(info.columns)
            if any(c.index >= width for c in sheet.columns):
                raise AppError(ErrorCode.VALIDATION_ERROR, f"Ustun raqami {width - 1} dan katta bo'lmasligi kerak")
            columns = [c.model_dump() for c in sheet.columns]
        active = [c["name"] for c in columns if not c["skip"]]
        if not active:
            raise AppError(ErrorCode.VALIDATION_ERROR, "Kamida bitta ustun import qilinishi kerak")
        if len(set(active)) != len(active):
            raise AppError(ErrorCode.VALIDATION_ERROR, "Ustun nomlari takrorlanmasligi kerak")

        default_base = stem if len(body.sheets) == 1 else f"{stem}_{snake_case(info.sheet or '') or position + 1}"
        base = snake_case(sheet.table_name) if sheet.table_name else default_base
        table_name = _unique_name(base or "file", taken)

        if position == 0:
            target = uf
        else:
            # Qo'shimcha varaq: alohida yozuv, asl fayl nusxasi bilan (o'chirishda bir-biriga tegmaydi)
            new_id = uuid.uuid4()
            new_path = storage.upload_dir(new_id) / source_path.name
            _link_copy(source_path, new_path)
            target = UploadedFile(
                id=new_id,
                org_id=uf.org_id,
                data_source_id=files_source.id,
                original_name=uf.original_name,
                storage_path=storage.relative(new_path),
                size_bytes=uf.size_bytes,
                file_type=uf.file_type,
                uploaded_by=user.id,
                warnings=[],
            )
            db.add(target)
        target.sheet = info.sheet
        target.table_name = table_name
        target.status = FileStatus.UPLOADED
        target.error = None
        target.import_options = {
            "sheet": info.sheet,
            "header_row": sheet.header_row,
            "skip_rows": sheet.skip_rows,
            "delimiter": info.delimiter,
            "encoding": info.encoding,
            "columns": columns,
        }
        targets.append((target, table_name))

    db.flush()
    jobs = []
    for target, table_name in targets:
        job = create_job(
            db,
            org_id=user.org_id,
            type=JobType.IMPORT,
            target_id=target.id,
            created_by=user.id,
            params={"mode": "import"},
        )
        jobs.append(ImportJob(file_id=target.id, job_id=job.id, table_name=table_name))
        write_audit(
            db,
            AuditAction.FILE_IMPORT_REQUESTED,
            user_id=user.id,
            entity_type="file",
            entity_id=target.id,
            details={"table_name": table_name, "sheet": target.sheet},
            request=request,
        )
    db.commit()
    for item in jobs:
        enqueue(item.job_id)
    return ImportAccepted(jobs=jobs)


def _update_file(
    mode: str, file_id: uuid.UUID, upload: UploadFile, request: Request, user: User, db: DbSession
) -> JobAccepted:
    uf = _get_file(db, user, file_id)
    _ensure_owner(user, uf)
    if uf.table_id is None or uf.status != FileStatus.READY:
        raise conflict("Avval faylni import qiling")
    if active_job(db, JobType.IMPORT, uf.id):
        raise conflict("Bu fayl hozir yangilanmoqda")
    file_type, name = _file_type_of(upload)
    if file_type != uf.file_type:
        raise AppError(
            ErrorCode.FILE_PARSE_ERROR,
            f"Yangi fayl turi avvalgisi bilan bir xil bo'lishi kerak ({uf.file_type.value})",
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    stamp = utcnow().strftime("%Y%m%d%H%M%S")
    target = storage.upload_dir(uf.id) / f"{mode}_{stamp}_{uuid.uuid4().hex[:6]}.{file_type.value}"
    try:
        _save_upload(upload, target)
        check_signature(target, file_type)
    except FileParseError as exc:
        target.unlink(missing_ok=True)
        raise _parse_error(exc) from exc
    except AppError:
        target.unlink(missing_ok=True)
        raise

    job = create_job(
        db,
        org_id=user.org_id,
        type=JobType.IMPORT,
        target_id=uf.id,
        created_by=user.id,
        params={"mode": mode, "source_path": storage.relative(target), "original_name": name},
    )
    write_audit(
        db,
        AuditAction.FILE_REPLACED if mode == "replace" else AuditAction.FILE_APPENDED,
        user_id=user.id,
        entity_type="file",
        entity_id=uf.id,
        details={"name": name, "table_name": uf.table_name},
        request=request,
    )
    db.commit()
    enqueue(job.id)
    return JobAccepted(job_id=job.id, status="queued")


@router.post("/files/{file_id}/replace", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def replace_file(
    file_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession, file: Annotated[UploadFile, File()]
) -> JobAccepted:
    """Yangi fayl jadvalni to'liq almashtiradi. Ustunlar mos kelishi shart (grafiklar buzilmasligi uchun)."""
    return _update_file("replace", file_id, file, request, user, db)


@router.post("/files/{file_id}/append", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def append_file(
    file_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession, file: Annotated[UploadFile, File()]
) -> JobAccepted:
    """Yangi qatorlar jadval oxiriga qo'shiladi. Ustunlar tarkibi mos kelishi shart."""
    return _update_file("append", file_id, file, request, user, db)


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession) -> None:
    """Jadval, asl fayl va DuckDB fayli o'chiriladi."""
    uf = _get_file(db, user, file_id)
    _ensure_owner(user, uf)
    if active_job(db, JobType.IMPORT, uf.id):
        raise conflict("Fayl import qilinmoqda, tugashini kuting")
    if uf.table_id:
        table = db.get(DbTable, uf.table_id)
        if table is not None:
            db.delete(table)
    write_audit(
        db,
        AuditAction.FILE_DELETED,
        user_id=user.id,
        entity_type="file",
        entity_id=uf.id,
        details={"name": uf.original_name, "table_name": uf.table_name},
        request=request,
    )
    db.delete(uf)
    db.commit()
    storage.remove_file_data(file_id)
