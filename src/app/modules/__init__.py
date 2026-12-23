"""Module registry.

Adding a module = create `app/modules/<name>/` (models, schemas, repository, service, provider,
router, tasks) and register it below. A `tasks.py` is also added to
the `worker` command in `mise.toml` (and to `scheduler` when it holds a scheduled task).
"""

from fastapi import APIRouter

from app.modules.auth.provider import AuthProvider
from app.modules.auth.router import accounts_router
from app.modules.auth.router import router as auth_router
from app.modules.files.provider import FilesProvider
from app.modules.files.router import router as files_router
from app.modules.health.router import router as health_router
from app.modules.tasks.provider import TasksProvider
from app.modules.tasks.router import router as tasks_router
from app.modules.users.provider import UsersProvider
from app.modules.users.router import router as users_router

MODULE_PROVIDERS = [UsersProvider, AuthProvider, TasksProvider, FilesProvider]

MODULE_ROUTERS: list[APIRouter] = [
    health_router,
    auth_router,
    users_router,
    accounts_router,
    tasks_router,
    files_router,
]
