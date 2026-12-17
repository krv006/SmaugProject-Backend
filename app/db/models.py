"""Alembic autogenerate uchun barcha modellarni bitta joyda import qilish."""

from app.audit.models import AuditLog
from app.collections.models import Collection, CollectionPermission
from app.dashboards.models import Dashboard, DashboardCard
from app.datasources.models import DataSource, DataSourcePermission, DbColumn, DbTable
from app.db.base import Base
from app.fields.models import SemanticField, SemanticFieldColumn
from app.files.models import UploadedFile
from app.jobs.models import Job
from app.query.models import QueryExecution
from app.questions.models import Question
from app.users.models import Group, GroupMember, Organization, User

__all__ = [
    "AuditLog",
    "Base",
    "Collection",
    "CollectionPermission",
    "Dashboard",
    "DashboardCard",
    "DataSource",
    "DataSourcePermission",
    "DbColumn",
    "DbTable",
    "Group",
    "GroupMember",
    "Job",
    "Organization",
    "QueryExecution",
    "Question",
    "SemanticField",
    "SemanticFieldColumn",
    "UploadedFile",
    "User",
]
