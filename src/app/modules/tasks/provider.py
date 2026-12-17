from dishka import Provider, Scope, provide  # pyright: ignore[reportUnknownVariableType] -- dishka's `provide` overloads are partly untyped

from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.service import TaskService


class TasksProvider(Provider):
    scope = Scope.REQUEST

    repository = provide(TaskRepository)
    service = provide(TaskService)
