"""Background jobs of the tasks module."""

import structlog
from dishka import AsyncContainer

from app.broker import WorkerContainer, broker
from app.modules.tasks.service import TaskService

logger = structlog.get_logger(__name__)


@broker.task(schedule=[{"cron": "0 * * * *"}])
async def remind_due_tasks(container: AsyncContainer = WorkerContainer) -> None:
    """Hourly: email owners of open tasks due within a day."""
    async with container() as scope:
        service = await scope.get(TaskService)
        sent = await service.remind_due()
    logger.info("task_reminders_sent", count=sent)
