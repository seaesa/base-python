import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, func

from app.modules.tasks.models import Task, TaskStatus
from app.modules.tasks.schemas import TaskFilter
from app.shared.repository import BaseRepository


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TaskRepository(BaseRepository[Task]):
    model = Task

    async def list_page(
        self, params: TaskFilter, owner_id: uuid.UUID | None
    ) -> tuple[Sequence[Task], int]:
        filters: list[ColumnElement[bool]] = []
        if owner_id is not None:
            filters.append(Task.owner_id == owner_id)
        if params.status is not None:
            filters.append(Task.status == params.status)
        if params.q:
            needle = f"%{_escape_like(params.q.lower())}%"
            filters.append(func.lower(Task.title).like(needle, escape="\\"))
        return await self.page(
            self._select(*filters),
            [Task.created_at.desc(), Task.id.desc()],
            params.offset,
            params.page_size,
        )

    async def due_before(self, moment: datetime) -> Sequence[Task]:
        return await self.list(
            Task.due_at.is_not(None),
            Task.due_at <= moment,
            Task.reminded_at.is_(None),
            Task.status != TaskStatus.DONE,
            order_by=[Task.due_at],
        )
