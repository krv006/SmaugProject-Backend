import uuid
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AdminUser, AnalystUser, CurrentUser, DbSession
from app.core.errors import AppError, ErrorCode, conflict
from app.datasources import drivers
from app.datasources.models import (
    AccessLevel,
    DataSource,
    DataSourcePermission,
    DbTable,
    SourceEngine,
)
from app.datasources.schemas import (
    ColumnOut,
    ColumnValuesOut,
    ConnectionCheckOut,
    ConnectionFields,
    DataSourceCreate,
    DataSourceOut,
    DataSourceSaved,
    DataSourceTest,
    DataSourceUpdate,
    JobAccepted,
    PermissionOut,
    PermissionsUpdate,
    SchemaOut,
    SchemaTreeOut,
    TableOut,
    TablePreviewOut,
)
from app.datasources.service import (
    access_level,
    encrypt_secret,
    ensure_name_free,
    get_column,
    get_source,
    get_table,
    require_access,
)
from app.datasources.sync import preview_rows
from app.files.importer import preview_file_table
from app.files.models import UploadedFile
from app.jobs.models import JobType
from app.jobs.service import active_job, create_job, enqueue
from app.users.models import Group, User

router = APIRouter(tags=["data-sources"])

PREVIEW_LIMIT = 100


def _out(ds: DataSource, level: AccessLevel, **extra: Any) -> dict[str, Any]:
    data = {c: getattr(ds, c) for c in DataSourceOut.model_fields if c not in ("has_password", "access_level")}
    return {**data, "has_password": ds.secret_encrypted is not None, "access_level": level, **extra}


def _check(params: drivers.ConnParams) -> ConnectionCheckOut:
    try:
        result = drivers.check_connection(params)
    except drivers.SourceConnectionError as exc:
        raise AppError(
            ErrorCode.CONNECTION_FAILED,
            exc.message,
            status.HTTP_400_BAD_REQUEST,
            details={"reason": exc.reason, "detail": exc.detail},
        ) from exc
    read_only = not result.write_privileges
    return ConnectionCheckOut(
        ok=True,
        server_version=result.server_version,
        read_only=read_only,
        write_privileges=result.write_privileges,
        warning=None
        if read_only
        else "Foydalanuvchida yozish huquqi bor. Xavfsizlik uchun read-only foydalanuvchi bilan ulaning.",
        readonly_sql=None if read_only else drivers.readonly_sql(params.engine, params.database),
    )


def _params(body: ConnectionFields, password: str | None) -> drivers.ConnParams:
    return drivers.ConnParams(
        engine=SourceEngine(body.engine),
        host=body.host,
        port=body.port,
        database=body.database,
        username=body.username,
        password=password,
        options=body.options.model_dump(),
    )


def _start_sync(db: DbSession, ds: DataSource, user: User) -> uuid.UUID:
    existing = active_job(db, JobType.SYNC, ds.id)
    if existing:
        return existing.id
    job = create_job(db, org_id=ds.org_id, type=JobType.SYNC, target_id=ds.id, created_by=user.id)
    return job.id


# ---------------------------------------------------------------- Manbalar


@router.get("/data-sources", response_model=list[DataSourceOut])
def list_data_sources(user: AnalystUser, db: DbSession) -> list[dict[str, Any]]:
    """Admin hamma manbani, Analyst ruxsat berilganlarini ko'radi."""
    sources = db.scalars(select(DataSource).where(DataSource.org_id == user.org_id).order_by(DataSource.name))
    result = []
    for ds in sources:
        level = access_level(db, user, ds)
        if level != AccessLevel.NONE:
            result.append(_out(ds, level))
    return result


@router.post("/data-sources/test", response_model=ConnectionCheckOut)
def test_connection(body: DataSourceTest, admin: AdminUser, db: DbSession) -> ConnectionCheckOut:
    """Saqlamasdan ulanishni tekshiradi (10 soniya ichida natija)."""
    password = body.password
    if password is None and body.data_source_id:
        ds = get_source(db, admin.org_id, body.data_source_id)
        password = drivers.params_from_source(ds).password
    return _check(_params(body, password))


@router.post("/data-sources", response_model=DataSourceSaved, status_code=status.HTTP_201_CREATED)
def create_data_source(body: DataSourceCreate, request: Request, admin: AdminUser, db: DbSession) -> dict[str, Any]:
    """Ulanishni tekshiradi, parolni shifrlab saqlaydi va sxema sinxronizatsiyasini boshlaydi."""
    ensure_name_free(db, admin.org_id, body.name)
    check = _check(_params(body, body.password))
    ds = DataSource(
        org_id=admin.org_id,
        name=body.name,
        engine=SourceEngine(body.engine),
        host=body.host,
        port=body.port,
        database=body.database,
        username=body.username,
        secret_encrypted=encrypt_secret(body.password),
        options=body.options.model_dump(),
        created_by=admin.id,
    )
    db.add(ds)
    db.flush()
    job_id = _start_sync(db, ds, admin)
    write_audit(
        db,
        AuditAction.DATASOURCE_CREATED,
        user_id=admin.id,
        entity_type="data_source",
        entity_id=ds.id,
        details={"name": ds.name, "engine": ds.engine.value, "host": ds.host, "read_only": check.read_only},
        request=request,
    )
    db.commit()
    enqueue(job_id)
    db.refresh(ds)
    return _out(ds, AccessLevel.SQL, check=check, sync_job_id=job_id)


@router.get("/data-sources/{ds_id}", response_model=DataSourceOut)
def read_data_source(ds_id: uuid.UUID, user: AnalystUser, db: DbSession) -> dict[str, Any]:
    ds = get_source(db, user.org_id, ds_id)
    level = require_access(db, user, ds, AccessLevel.QUERY_BUILDER)
    return _out(ds, level)


_CONNECTION_FIELDS = ("host", "port", "database", "username", "password", "options")


@router.patch("/data-sources/{ds_id}", response_model=DataSourceSaved)
def update_data_source(
    ds_id: uuid.UUID, body: DataSourceUpdate, request: Request, admin: AdminUser, db: DbSession
) -> dict[str, Any]:
    """Ulanish maydonlari o'zgarsa, ulanish qayta tekshiriladi va sinxronizatsiya boshlanadi."""
    ds = get_source(db, admin.org_id, ds_id)
    data = body.model_dump(exclude_unset=True)
    if ds.is_files and set(data) - {"name"}:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Fayllar manbasida faqat nomni o'zgartirish mumkin")
    if data.get("name"):
        ensure_name_free(db, admin.org_id, data["name"], exclude=ds.id)
        ds.name = data["name"]

    check: ConnectionCheckOut | None = None
    job_id: uuid.UUID | None = None
    changed = [f for f in _CONNECTION_FIELDS if f in data and data[f] is not None]
    if changed:
        current = drivers.params_from_source(ds)
        options = {**ds.options, **(data["options"] or {})} if "options" in data else ds.options
        merged = drivers.ConnParams(
            engine=ds.engine,
            host=data.get("host") or current.host,
            port=data.get("port", current.port),
            database=data.get("database") or current.database,
            username=data.get("username") or current.username,
            password=data["password"] if data.get("password") is not None else current.password,
            options=options,
        )
        check = _check(merged)
        ds.host, ds.port, ds.database, ds.username = merged.host, merged.port, merged.database, merged.username
        ds.options = options
        if data.get("password") is not None:
            ds.secret_encrypted = encrypt_secret(data["password"])
        drivers.dispose_engine(ds.id)
        job_id = _start_sync(db, ds, admin)

    write_audit(
        db,
        AuditAction.DATASOURCE_UPDATED,
        user_id=admin.id,
        entity_type="data_source",
        entity_id=ds.id,
        details={"fields": sorted(data)},  # parol qiymati yozilmaydi
        request=request,
    )
    db.commit()
    if job_id:
        enqueue(job_id)
    db.refresh(ds)
    return _out(ds, AccessLevel.SQL, check=check, sync_job_id=job_id)


@router.delete("/data-sources/{ds_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_data_source(ds_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> None:
    ds = get_source(db, admin.org_id, ds_id)
    if ds.is_files:
        raise conflict("Fayllar manbasini o'chirib bo'lmaydi; fayllarni alohida o'chiring")
    write_audit(
        db,
        AuditAction.DATASOURCE_DELETED,
        user_id=admin.id,
        entity_type="data_source",
        entity_id=ds.id,
        details={"name": ds.name, "engine": ds.engine.value},
        request=request,
    )
    db.delete(ds)
    db.commit()
    drivers.dispose_engine(ds_id)


@router.post("/data-sources/{ds_id}/sync", response_model=JobAccepted, status_code=status.HTTP_202_ACCEPTED)
def sync_data_source(ds_id: uuid.UUID, request: Request, admin: AdminUser, db: DbSession) -> JobAccepted:
    """Qo'lda sinxronlash. Sinxronizatsiya ketayotgan bo'lsa, o'sha vazifa qaytariladi."""
    ds = get_source(db, admin.org_id, ds_id)
    if ds.is_files:
        raise AppError(ErrorCode.VALIDATION_ERROR, "Fayllar manbasi import paytida o'zi yangilanadi")
    already = active_job(db, JobType.SYNC, ds.id)
    job_id = _start_sync(db, ds, admin)
    if not already:
        write_audit(
            db,
            AuditAction.DATASOURCE_SYNC_REQUESTED,
            user_id=admin.id,
            entity_type="data_source",
            entity_id=ds.id,
            request=request,
        )
    db.commit()
    if not already:
        enqueue(job_id)
    return JobAccepted(job_id=job_id, status="queued" if not already else already.status.value)


@router.get("/data-sources/{ds_id}/schema", response_model=SchemaTreeOut)
def read_schema(ds_id: uuid.UUID, user: AnalystUser, db: DbSession) -> SchemaTreeOut:
    """Data browser: sxema -> jadval -> ustun daraxti (faqat faol jadvallar)."""
    ds = get_source(db, user.org_id, ds_id)
    require_access(db, user, ds, AccessLevel.QUERY_BUILDER)
    tables = db.scalars(
        select(DbTable)
        .where(DbTable.data_source_id == ds.id, DbTable.is_active.is_(True))
        .options(selectinload(DbTable.columns))
        .order_by(DbTable.schema, DbTable.name)
    ).all()
    grouped: dict[str, list[TableOut]] = defaultdict(list)
    for t in tables:
        grouped[t.schema].append(
            TableOut(
                id=t.id,
                schema_name=t.schema,
                name=t.name,
                type=t.type,
                row_estimate=t.row_estimate,
                columns=[ColumnOut.model_validate(c) for c in t.columns if c.is_active],
            )
        )
    return SchemaTreeOut(
        data_source_id=ds.id,
        sync_status=ds.sync_status,
        last_synced_at=ds.last_synced_at,
        schemas=[SchemaOut(name=name, tables=items) for name, items in grouped.items()],
    )


# ---------------------------------------------------------------- Ruxsatlar


def _permissions(db: DbSession, ds: DataSource) -> list[PermissionOut]:
    rows = db.execute(
        select(DataSourcePermission, Group.name)
        .join(Group, Group.id == DataSourcePermission.group_id)
        .where(DataSourcePermission.data_source_id == ds.id)
        .order_by(Group.name)
    )
    return [PermissionOut(group_id=p.group_id, group_name=name, level=p.level) for p, name in rows]


@router.get("/data-sources/{ds_id}/permissions", response_model=list[PermissionOut])
def read_permissions(ds_id: uuid.UUID, admin: AdminUser, db: DbSession) -> list[PermissionOut]:
    return _permissions(db, get_source(db, admin.org_id, ds_id))


@router.put("/data-sources/{ds_id}/permissions", response_model=list[PermissionOut])
def replace_permissions(
    ds_id: uuid.UUID, body: PermissionsUpdate, request: Request, admin: AdminUser, db: DbSession
) -> list[PermissionOut]:
    """Guruhlar ruxsatini to'liq almashtiradi. Ro'yxatda yo'q guruh: none."""
    ds = get_source(db, admin.org_id, ds_id)
    group_ids = {p.group_id for p in body.permissions}
    if len(group_ids) != len(body.permissions):
        raise AppError(ErrorCode.VALIDATION_ERROR, "Guruh ro'yxatda bir martadan bo'lishi kerak")
    found = set(db.scalars(select(Group.id).where(Group.org_id == admin.org_id, Group.id.in_(group_ids))))
    if found != group_ids:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            "Guruh topilmadi",
            details={"group_ids": [str(g) for g in group_ids - found]},
        )
    db.execute(delete(DataSourcePermission).where(DataSourcePermission.data_source_id == ds.id))
    for p in body.permissions:
        if p.level != AccessLevel.NONE:
            db.add(DataSourcePermission(data_source_id=ds.id, group_id=p.group_id, level=p.level))
    write_audit(
        db,
        AuditAction.DATASOURCE_PERMISSIONS_CHANGED,
        user_id=admin.id,
        entity_type="data_source",
        entity_id=ds.id,
        details={"permissions": [{"group_id": str(p.group_id), "level": p.level.value} for p in body.permissions]},
        request=request,
    )
    db.commit()
    return _permissions(db, ds)


# ---------------------------------------------------------------- Jadvallar va ustunlar


@router.get("/tables/{table_id}/preview", response_model=TablePreviewOut, tags=["tables"])
def preview_table(table_id: uuid.UUID, user: AnalystUser, db: DbSession) -> TablePreviewOut:
    """Birinchi 100 qator va ustunlar statistikasi (statistika skanerlashdan)."""
    table, ds = get_table(db, user.org_id, table_id)
    require_access(db, user, ds, AccessLevel.QUERY_BUILDER)
    if not table.is_active:
        raise AppError(ErrorCode.NOT_FOUND, "Jadval manbada topilmadi", status.HTTP_404_NOT_FOUND)
    try:
        if ds.is_files:
            uf = db.scalar(select(UploadedFile).where(UploadedFile.table_id == table.id))
            if uf is None:
                raise AppError(ErrorCode.NOT_FOUND, "Fayl topilmadi", status.HTTP_404_NOT_FOUND)
            _, rows = preview_file_table(uf.id, PREVIEW_LIMIT)
        else:
            _, rows = preview_rows(drivers.get_engine(ds), table, PREVIEW_LIMIT)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001 - manba xatosi foydalanuvchiga aniq qaytariladi
        error = drivers.classify_error(exc)
        code = ErrorCode.QUERY_TIMEOUT if error.reason == "timeout" else ErrorCode.QUERY_FAILED
        raise AppError(code, error.message, details={"reason": error.reason, "detail": error.detail}) from exc
    return TablePreviewOut(
        table_id=table.id,
        columns=[ColumnOut.model_validate(c) for c in table.columns if c.is_active],
        rows=rows,
    )


@router.get("/columns/{column_id}/values", response_model=ColumnValuesOut, tags=["tables"])
def column_values(column_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ColumnValuesOut:
    """Filtr qiymatlari uchun keshlangan noyob qiymatlar (kuniga bir marta yangilanadi).

    Manbaga ruxsat talab qilinadi: aks holda istalgan foydalanuvchi istalgan ustun qiymatlarini o'qiy oladi.
    """
    col = get_column(db, user.org_id, column_id)
    _, ds = get_table(db, user.org_id, col.table_id)
    require_access(db, user, ds, AccessLevel.QUERY_BUILDER)
    return ColumnValuesOut(column_id=col.id, values=col.cached_values)
