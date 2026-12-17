import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TaskStatus(StrEnum):
    TODO = "todo"
    DOING = "doing"
    DONE = "done"


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tasks"

    # Referenced by id only: another module's model is never imported here.
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[TaskStatus] = mapped_column(String(16), default=TaskStatus.TODO)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Set when the due-soon reminder went out, so the hourly job sends it once.
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


# The list reads one owner's tasks newest first: this index serves it without a sort.
Index("ix_tasks_owner_created", Task.owner_id, Task.created_at.desc(), Task.id.desc())
# The reminder job scans open tasks by due date.
Index("ix_tasks_due_open", Task.due_at, postgresql_where=Task.reminded_at.is_(None))
