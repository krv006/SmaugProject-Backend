import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.collections.models import CollectionLevel
from app.questions.models import VizType


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: uuid.UUID | None = Field(None, description="null: yuqori daraja (faqat Admin)")


class CollectionUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    parent_id: uuid.UUID | None = None


class CollectionOut(BaseModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    is_personal: bool = Field(description="Shaxsiy kolleksiya yoki uning ichidagi kolleksiya")
    owner_id: uuid.UUID | None
    level: CollectionLevel = Field(description="Joriy foydalanuvchining darajasi")
    created_at: datetime


class QuestionItem(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    viz_type: VizType
    updated_at: datetime


class DashboardItem(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    updated_at: datetime


class CollectionItems(CollectionOut):
    collections: list[CollectionOut]
    questions: list[QuestionItem]
    dashboards: list[DashboardItem]


class CollectionPermissionItem(BaseModel):
    group_id: uuid.UUID
    level: CollectionLevel


class CollectionPermissionOut(CollectionPermissionItem):
    group_name: str


class CollectionPermissionsUpdate(BaseModel):
    permissions: list[CollectionPermissionItem] = Field(max_length=200)
