"""The task queue on taskiq: Redis Streams in dev and production, in-process in tests.

Kept apart from `app.worker` so services can queue tasks without importing the worker's container,
which imports every service.
"""

from dishka import AsyncContainer
from taskiq import AsyncBroker, InMemoryBroker, TaskiqDepends, TaskiqState
from taskiq_redis import RedisStreamBroker

from app.core.config import get_settings

# Redis keeps acknowledged messages until the stream is trimmed. Far above any normal backlog,
# because trimming would also drop messages still waiting.
STREAM_MAX_LENGTH = 50_000

settings = get_settings()

# Tests run each task inline, inside the request that queued it; tests/conftest.py starts it.
broker: AsyncBroker = (
    InMemoryBroker(await_inplace=True)
    if settings.environment == "test"
    else RedisStreamBroker(
        settings.task_broker_url,
        maxlen=STREAM_MAX_LENGTH,
        # Without a timeout, a worker killed while taking over a crashed one's messages would
        # keep the others from ever doing it.
        unacknowledged_lock_timeout=60,
    )
)


def _container(state: TaskiqState = TaskiqDepends()) -> AsyncContainer:  # pyright: ignore[reportCallInDefaultInitializer] -- taskiq injects dependencies through defaults
    container: AsyncContainer = state.container
    return container


# A task takes `container: AsyncContainer = WorkerContainer` and opens a scope per run.
WorkerContainer: AsyncContainer = TaskiqDepends(_container)
