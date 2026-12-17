import uuid
from datetime import UTC, datetime, timedelta
from html import escape

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import TaskCreate, TaskFilter, TaskRead, TaskUpdate
from app.modules.tasks.templates import due_soon_email
from app.modules.users.models import User
from app.modules.users.service import UserService
from app.shared.permissions import Permission
from app.shared.schemas import Page

REMIND_AHEAD = timedelta(days=1)


class TaskService:
    def __init__(
        self,
        session: AsyncSession,
        tasks: TaskRepository,
        users: UserService,
        settings: Settings,
    ) -> None:
        self.session = session
        self.tasks = tasks
        self.users = users
        self.settings = settings

    async def list(self, params: TaskFilter, actor: User) -> Page[TaskRead]:
        """Your own tasks; with `tasks:read-all`, everyone's (or one person's via `ownerId`)."""
        sees_all = Permission.TASKS_READ_ALL in actor.permissions
        owner_id = params.owner_id if sees_all else actor.id
        rows, total = await self.tasks.list_page(params, owner_id)
        return Page[TaskRead](
            items=[TaskRead.model_validate(task) for task in rows],
            total=total,
            page=params.page,
            page_size=params.page_size,
        )

    async def get(self, task_id: uuid.UUID, actor: User) -> Task:
        task = await self.tasks.get(task_id)
        readable = task is not None and (
            task.owner_id == actor.id or Permission.TASKS_READ_ALL in actor.permissions
        )
        if task is None or not readable:
            # Someone else's task answers 404 like a missing one: ids do not leak.
            raise NotFoundError("Task not found")
        return task

    async def create(self, data: TaskCreate, actor: User) -> Task:
        task = await self.tasks.create(owner_id=actor.id, **data.model_dump())
        await self.session.commit()
        return task

    async def update(self, task_id: uuid.UUID, data: TaskUpdate, actor: User) -> Task:
        task = await self._own(task_id, actor)
        changes = data.model_dump(exclude_unset=True)
        if "due_at" in changes:
            changes["reminded_at"] = None  # a new due date earns a new reminder
        task = await self.tasks.update(task, **changes)
        await self.session.commit()
        return task

    async def delete(self, task_id: uuid.UUID, actor: User) -> None:
        await self.tasks.delete(await self._own(task_id, actor))
        await self.session.commit()

    async def remind_due(self, now: datetime | None = None) -> int:
        """Email each owner whose open task is due within a day, once per due date."""
        moment = (now or datetime.now(UTC)) + REMIND_AHEAD
        due = await self.tasks.due_before(moment)
        emails = await self.users.emails(task.owner_id for task in due)
        reminded = [task for task in due if task.owner_id in emails]
        for task in reminded:
            await self.tasks.update(task, reminded_at=datetime.now(UTC))
        await self.session.commit()
        # After the commit: a rollback cannot un-send an email.
        from app.modules.users.tasks import send_email  # noqa: PLC0415 -- the worker imports this module

        for task in reminded:
            link = self.settings.task_url.format(id=task.id)
            mail = due_soon_email(escape(task.title), link)
            send_email.delay(emails[task.owner_id], mail.subject, mail.text, mail.html)
        return len(reminded)

    async def _own(self, task_id: uuid.UUID, actor: User) -> Task:
        """Only the owner changes a task; managers may read it, not edit it."""
        task = await self.tasks.get(task_id)
        if task is None or task.owner_id != actor.id:
            raise NotFoundError("Task not found")
        return task
