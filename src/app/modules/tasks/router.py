import uuid
from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Path, Query, status

from app.modules.auth.dependencies import require_permission
from app.modules.tasks.schemas import TaskCreate, TaskFilter, TaskRead, TaskUpdate
from app.modules.tasks.service import TaskService
from app.modules.users.models import User
from app.shared.permissions import Permission
from app.shared.schemas import Page

TaskId = Annotated[uuid.UUID, Path(alias="taskId")]
Member = Annotated[User, require_permission(Permission.TASKS_WRITE)]

router = APIRouter(prefix="/tasks", tags=["tasks"], route_class=DishkaRoute)


@router.get("")
async def list_tasks(
    params: Annotated[TaskFilter, Query()], user: Member, service: FromDishka[TaskService]
) -> Page[TaskRead]:
    return await service.list(params, user)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_task(data: TaskCreate, user: Member, service: FromDishka[TaskService]) -> TaskRead:
    return TaskRead.model_validate(await service.create(data, user))


@router.get("/{taskId}")
async def get_task(task_id: TaskId, user: Member, service: FromDishka[TaskService]) -> TaskRead:
    return TaskRead.model_validate(await service.get(task_id, user))


@router.patch("/{taskId}")
async def update_task(
    task_id: TaskId, data: TaskUpdate, user: Member, service: FromDishka[TaskService]
) -> TaskRead:
    return TaskRead.model_validate(await service.update(task_id, data, user))


@router.delete("/{taskId}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: TaskId, user: Member, service: FromDishka[TaskService]) -> None:
    await service.delete(task_id, user)
