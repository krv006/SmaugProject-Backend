import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.crypto import encrypt
from app.core.errors import conflict, forbidden, not_found
from app.datasources.models import (
    ACCESS_RANK,
    AccessLevel,
    DataSource,
    DataSourcePermission,
    DbColumn,
    DbTable,
    SourceEngine,
)
from app.users.models import GroupMember, Role, User

FILES_SOURCE_NAME = "Yuklangan fayllar"


def get_source(db: Session, org_id: uuid.UUID, ds_id: uuid.UUID) -> DataSource:
    ds = db.get(DataSource, ds_id)
    if ds is None or ds.org_id != org_id:
        raise not_found("Ma'lumot manbasi")
    return ds


def name_taken(db: Session, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> bool:
    query = select(func.count(DataSource.id)).where(
        DataSource.org_id == org_id, func.lower(DataSource.name) == name.lower()
    )
    if exclude:
        query = query.where(DataSource.id != exclude)
    return bool(db.scalar(query))


def ensure_name_free(db: Session, org_id: uuid.UUID, name: str, exclude: uuid.UUID | None = None) -> None:
    if name_taken(db, org_id, name, exclude):
        raise conflict("Bu nomli manba allaqachon bor")


def encrypt_secret(password: str | None) -> str | None:
    return encrypt(json.dumps({"password": password})) if password is not None else None


def get_files_source(db: Session, org_id: uuid.UUID) -> DataSource:
    """Tashkilotning ichki "Yuklangan fayllar" manbasi (birinchi yuklashda yaratiladi)."""
    ds = db.scalar(select(DataSource).where(DataSource.org_id == org_id, DataSource.engine == SourceEngine.FILES))
    if ds is None:
        name = FILES_SOURCE_NAME
        if name_taken(db, org_id, name):
            name = f"{FILES_SOURCE_NAME} (ichki)"
        ds = DataSource(org_id=org_id, name=name, engine=SourceEngine.FILES, options={})
        db.add(ds)
        db.flush()
    return ds


def access_level(db: Session, user: User, ds: DataSource) -> AccessLevel:
    """Foydalanuvchining manbaga kirish darajasi (TZ: none / query_builder / sql).

    Admin hamma manbada sql. Viewer manbaga to'g'ridan-to'g'ri kirmaydi. Analyst: guruhlari orqali
    berilgan eng yuqori daraja; ichki fayllar manbasida (o'zlari yuklaydi) doim sql.
    """
    if user.role == Role.ADMIN:
        return AccessLevel.SQL
    if user.role != Role.ANALYST:
        return AccessLevel.NONE
    if ds.is_files:
        return AccessLevel.SQL
    levels = db.scalars(
        select(DataSourcePermission.level)
        .join(GroupMember, GroupMember.group_id == DataSourcePermission.group_id)
        .where(DataSourcePermission.data_source_id == ds.id, GroupMember.user_id == user.id)
    ).all()
    return max(levels, key=lambda level: ACCESS_RANK[level], default=AccessLevel.NONE)


def require_access(db: Session, user: User, ds: DataSource, minimum: AccessLevel) -> AccessLevel:
    level = access_level(db, user, ds)
    if ACCESS_RANK[level] < ACCESS_RANK[minimum]:
        raise forbidden("Bu manbaga ruxsat yo'q")
    return level


def get_table(db: Session, org_id: uuid.UUID, table_id: uuid.UUID) -> tuple[DbTable, DataSource]:
    row = db.execute(
        select(DbTable, DataSource)
        .join(DataSource, DataSource.id == DbTable.data_source_id)
        .where(DbTable.id == table_id, DataSource.org_id == org_id)
    ).first()
    if row is None:
        raise not_found("Jadval")
    return row[0], row[1]


def get_column(db: Session, org_id: uuid.UUID, column_id: uuid.UUID) -> DbColumn:
    col = db.scalar(
        select(DbColumn)
        .join(DbTable, DbTable.id == DbColumn.table_id)
        .join(DataSource, DataSource.id == DbTable.data_source_id)
        .where(DbColumn.id == column_id, DataSource.org_id == org_id)
    )
    if col is None:
        raise not_found("Ustun")
    return col
