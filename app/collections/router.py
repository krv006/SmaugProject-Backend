import uuid

from fastapi import APIRouter, Request, status
from sqlalchemy import delete, select

from app.audit.service import AuditAction, write_audit
from app.auth.deps import AdminUser, AnalystUser, CurrentUser, DbSession
from app.collections.models import Collection, CollectionPermission
from app.collections.schemas import (
    CollectionCreate,
    CollectionItems,
    CollectionOut,
    CollectionPermissionOut,
    CollectionPermissionsUpdate,
    CollectionUpdate,
    DashboardItem,
    QuestionItem,
)
from app.collections.service import MAX_DEPTH, CollectionAccess, get_collection, personal_collection, require_edit
from app.core.errors import AppError, ErrorCode, conflict, forbidden
from app.dashboards.models import Dashboard
from app.questions.models import Question
from app.users.models import Group, Role, User

router = APIRouter(prefix="/collections", tags=["collections"])


def _invalid(message: str, **details: object) -> AppError:
    return AppError(ErrorCode.VALIDATION_ERROR, message, 422, details=dict(details))


def _out(collection: Collection, access: CollectionAccess) -> CollectionOut:
    level = access.level(collection.id)
    assert level is not None
    return CollectionOut(
        id=collection.id,
        name=collection.name,
        parent_id=collection.parent_id,
        is_personal=access.is_personal(collection.id),
        owner_id=collection.owner_id,
        level=level,
        created_at=collection.created_at,
    )


def _audit(
    db: DbSession, action: AuditAction, user: User, collection: Collection, request: Request, **details: object
) -> None:
    write_audit(
        db,
        action,
        user_id=user.id,
        entity_type="collection",
        entity_id=collection.id,
        details={"name": collection.name, **details},
        request=request,
    )


@router.get("", response_model=list[CollectionOut])
def list_collections(user: CurrentUser, db: DbSession) -> list[CollectionOut]:
    """Foydalanuvchi ko'ra oladigan kolleksiyalar (tekis ro'yxat, daraxt parent_id orqali).

    Shaxsiy kolleksiya kerak bo'lsa shu yerda yaratiladi. Admin boshqalarning shaxsiy kolleksiyalarini
    ro'yxatda ko'rmaydi, lekin id orqali ochadi.
    """
    personal_collection(db, user)
    db.commit()
    access = CollectionAccess(db, user)
    collections = db.scalars(select(Collection).where(Collection.org_id == user.org_id).order_by(Collection.name))
    result = []
    for collection in collections:
        if not access.can_view(collection.id):
            continue
        root = access.root(collection.id)
        if root is not None and root.is_personal and root.owner_id != user.id:
            continue
        result.append(_out(collection, access))
    return result


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
def create_collection(body: CollectionCreate, request: Request, user: AnalystUser, db: DbSession) -> CollectionOut:
    """Yuqori darajadagi kolleksiyani faqat Admin yaratadi; ichki kolleksiya uchun ota kolleksiyaga edit kerak.
    Ota kolleksiya guruh ruxsatlari yangi kolleksiyaga nusxalanadi."""
    access = CollectionAccess(db, user)
    if body.parent_id is None:
        if user.role != Role.ADMIN:
            raise forbidden("Yuqori darajadagi kolleksiyani faqat Admin yaratadi")
    else:
        require_edit(db, user, body.parent_id, access)
        if access.depth(body.parent_id) >= MAX_DEPTH:
            raise _invalid(f"Kolleksiyalar ichma-ich {MAX_DEPTH} darajadan oshmaydi")
    collection = Collection(org_id=user.org_id, name=body.name, parent_id=body.parent_id, owner_id=user.id)
    db.add(collection)
    db.flush()
    if body.parent_id is not None:
        for perm in db.scalars(
            select(CollectionPermission).where(CollectionPermission.collection_id == body.parent_id)
        ):
            db.add(CollectionPermission(collection_id=collection.id, group_id=perm.group_id, level=perm.level))
    _audit(db, AuditAction.COLLECTION_CREATED, user, collection, request)
    db.commit()
    db.refresh(collection)
    return _out(collection, CollectionAccess(db, user))


@router.get("/{collection_id}", response_model=CollectionItems)
def read_collection(collection_id: uuid.UUID, user: CurrentUser, db: DbSession) -> CollectionItems:
    """Kolleksiya va uning ichidagilar: ichki kolleksiyalar, savollar, dashboardlar."""
    access = CollectionAccess(db, user)
    collection = get_collection(db, user, collection_id, access)
    children = db.scalars(
        select(Collection).where(Collection.parent_id == collection.id).order_by(Collection.name)
    ).all()
    questions = db.scalars(
        select(Question).where(Question.collection_id == collection.id).order_by(Question.name)
    ).all()
    dashboards = db.scalars(
        select(Dashboard).where(Dashboard.collection_id == collection.id).order_by(Dashboard.name)
    ).all()
    return CollectionItems(
        **_out(collection, access).model_dump(),
        collections=[_out(c, access) for c in children if access.can_view(c.id)],
        questions=[
            QuestionItem(id=q.id, name=q.name, description=q.description, viz_type=q.viz_type, updated_at=q.updated_at)
            for q in questions
        ],
        dashboards=[
            DashboardItem(id=d.id, name=d.name, description=d.description, updated_at=d.updated_at) for d in dashboards
        ],
    )


@router.patch("/{collection_id}", response_model=CollectionOut)
def update_collection(
    collection_id: uuid.UUID, body: CollectionUpdate, request: Request, user: AnalystUser, db: DbSession
) -> CollectionOut:
    access = CollectionAccess(db, user)
    collection = get_collection(db, user, collection_id, access)
    if not access.can_edit(collection.id):
        raise forbidden("Bu kolleksiyani tahrirlash ruxsati yo'q")
    if collection.is_personal:
        raise conflict("Shaxsiy kolleksiyani o'zgartirib bo'lmaydi")
    data = body.model_dump(exclude_unset=True)
    if data.get("name"):
        collection.name = data["name"]
    if "parent_id" in data and data["parent_id"] != collection.parent_id:
        new_parent = data["parent_id"]
        if new_parent is None:
            if user.role != Role.ADMIN:
                raise forbidden("Yuqori darajaga faqat Admin ko'chiradi")
            if access.is_personal(collection.id):
                raise _invalid("Shaxsiy kolleksiya ichidagisini umumiyga ko'chirib bo'lmaydi")
        else:
            require_edit(db, user, new_parent, access)
            if access.is_descendant(new_parent, collection.id):
                raise _invalid("Kolleksiyani o'z ichiga ko'chirib bo'lmaydi")
            if access.is_personal(new_parent) != access.is_personal(collection.id):
                raise _invalid("Shaxsiy va umumiy kolleksiyalar orasida ko'chirib bo'lmaydi")
            if access.depth(new_parent) >= MAX_DEPTH:
                raise _invalid(f"Kolleksiyalar ichma-ich {MAX_DEPTH} darajadan oshmaydi")
        collection.parent_id = new_parent
    _audit(db, AuditAction.COLLECTION_UPDATED, user, collection, request)
    db.commit()
    db.refresh(collection)
    return _out(collection, CollectionAccess(db, user))


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(collection_id: uuid.UUID, request: Request, user: AnalystUser, db: DbSession) -> None:
    """Faqat bo'sh kolleksiya o'chiriladi: savollar va dashboardlar tasodifan yo'qolmasin."""
    access = CollectionAccess(db, user)
    collection = get_collection(db, user, collection_id, access)
    if not access.can_edit(collection.id):
        raise forbidden("Bu kolleksiyani o'chirish ruxsati yo'q")
    if collection.is_personal:
        raise conflict("Shaxsiy kolleksiyani o'chirib bo'lmaydi")
    for model, column in (
        (Collection, Collection.parent_id),
        (Question, Question.collection_id),
        (Dashboard, Dashboard.collection_id),
    ):
        if db.scalars(select(model.id).where(column == collection.id).limit(1)).first() is not None:
            raise conflict("Kolleksiya bo'sh emas: avval ichidagilarni ko'chiring yoki o'chiring")
    _audit(db, AuditAction.COLLECTION_DELETED, user, collection, request)
    db.delete(collection)
    db.commit()


def _permissions(db: DbSession, collection: Collection) -> list[CollectionPermissionOut]:
    rows = db.execute(
        select(CollectionPermission, Group.name)
        .join(Group, Group.id == CollectionPermission.group_id)
        .where(CollectionPermission.collection_id == collection.id)
        .order_by(Group.name)
    )
    return [CollectionPermissionOut(group_id=p.group_id, group_name=name, level=p.level) for p, name in rows]


def _shared(db: DbSession, admin: User, collection_id: uuid.UUID) -> Collection:
    access = CollectionAccess(db, admin)
    collection = get_collection(db, admin, collection_id, access)
    if access.is_personal(collection.id):
        raise conflict("Shaxsiy kolleksiyaga guruh ruxsati berilmaydi")
    return collection


@router.get("/{collection_id}/permissions", response_model=list[CollectionPermissionOut])
def read_permissions(collection_id: uuid.UUID, admin: AdminUser, db: DbSession) -> list[CollectionPermissionOut]:
    return _permissions(db, _shared(db, admin, collection_id))


@router.put("/{collection_id}/permissions", response_model=list[CollectionPermissionOut])
def replace_permissions(
    collection_id: uuid.UUID, body: CollectionPermissionsUpdate, request: Request, admin: AdminUser, db: DbSession
) -> list[CollectionPermissionOut]:
    """Guruhlar ruxsatini to'liq almashtiradi; ro'yxatda yo'q guruh kolleksiyani ko'rmaydi.
    Ichki kolleksiyalarga avtomatik tarqalmaydi."""
    collection = _shared(db, admin, collection_id)
    group_ids = {p.group_id for p in body.permissions}
    if len(group_ids) != len(body.permissions):
        raise _invalid("Guruh ro'yxatda bir martadan bo'lishi kerak")
    found = set(db.scalars(select(Group.id).where(Group.org_id == admin.org_id, Group.id.in_(group_ids))))
    if found != group_ids:
        raise _invalid("Guruh topilmadi", group_ids=[str(g) for g in group_ids - found])
    db.execute(delete(CollectionPermission).where(CollectionPermission.collection_id == collection.id))
    for p in body.permissions:
        db.add(CollectionPermission(collection_id=collection.id, group_id=p.group_id, level=p.level))
    _audit(
        db,
        AuditAction.COLLECTION_PERMISSIONS_CHANGED,
        admin,
        collection,
        request,
        permissions=[{"group_id": str(p.group_id), "level": p.level.value} for p in body.permissions],
    )
    db.commit()
    return _permissions(db, collection)
