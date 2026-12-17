from dishka import Provider, Scope, provide

from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.service import TaskService


class TasksProvider(Provider):
    scope = Scope.REQUEST

    repository = provide(TaskRepository)
    service = provide(TaskService)
