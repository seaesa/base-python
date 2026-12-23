"""Entry points of the background processes, `mise run worker` and `mise run scheduler`.

A new `tasks.py` is added to those commands in `mise.toml`. The worker acks a message only after
the task ran (`--ack-type when_executed`), so a crashed worker's messages go to another one after
the stream's idle timeout. The scheduler queues the tasks that carry a `schedule`: run exactly one.
"""

from taskiq import TaskiqEvents, TaskiqScheduler, TaskiqState
from taskiq.schedule_sources import LabelScheduleSource

from app.broker import broker
from app.core.worker_container import create_worker_container

scheduler = TaskiqScheduler(broker, sources=[LabelScheduleSource(broker)])


@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def _open_container(state: TaskiqState) -> None:
    """One container per worker process: tasks share its engine and Redis pools."""
    state.container = create_worker_container()


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def _close_container(state: TaskiqState) -> None:
    await state.container.close()
