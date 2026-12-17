"""Run async work to completion from a synchronous Celery task."""

import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor


def run_coroutine[T](work: Callable[[], Awaitable[T]]) -> T:
    """`task_always_eager` (tests) calls the task from inside a running loop, where
    `asyncio.run` is illegal, so the work finishes on a short-lived thread instead.
    """

    async def main() -> T:
        return await work()

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(main())
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, main()).result()
