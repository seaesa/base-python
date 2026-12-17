"""Celery jobs of the tasks module."""

import structlog
from dishka import AsyncContainer

from app.core.worker_container import run_async
from app.modules.tasks.service import TaskService
from app.worker import celery_app

logger = structlog.get_logger(__name__)


async def _remind(container: AsyncContainer) -> int:
    async with container() as request:
        service = await request.get(TaskService)
        return await service.remind_due()


@celery_app.task
def remind_due_tasks() -> None:
    """Hourly (see `beat_schedule`): email owners of open tasks due within a day."""
    sent = run_async(_remind)
    logger.info("task_reminders_sent", count=sent)
