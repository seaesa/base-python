import uuid
from datetime import datetime

from pydantic import Field

from app.modules.tasks.models import TaskStatus
from app.shared.pagination import PageParams
from app.shared.schemas import IsoDatetime, NotNull, Schema


class TaskRead(Schema):
    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    description: str
    status: TaskStatus
    due_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskCreate(Schema):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10_000)
    due_at: IsoDatetime | None = None


class TaskUpdate(Schema):
    """PATCH: an omitted field is left alone; `dueAt: null` clears the due date."""

    title: NotNull[str] = Field(default=None, min_length=1, max_length=200)
    description: NotNull[str] = Field(default=None, max_length=10_000)
    status: NotNull[TaskStatus] = None
    due_at: IsoDatetime | None = None


class TaskFilter(PageParams):
    status: TaskStatus | None = None
    q: str | None = Field(default=None, min_length=2, max_length=100)
    # Someone else's tasks; needs `tasks:read-all`.
    owner_id: uuid.UUID | None = None
