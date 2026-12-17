from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Response, status
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.health.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"], route_class=DishkaRoute)


@router.get("/live")
async def live_check() -> None:
    """Liveness: the process answers. Never checks dependencies, so a database outage does not
    make the orchestrator restart every replica."""


@router.get("")
async def health_check(
    response: Response, session: FromDishka[AsyncSession], redis: FromDishka[Redis]
) -> HealthStatus:
    """Readiness: 503 until Postgres and Redis answer, so traffic waits for a working replica."""
    database = (await session.execute(text("select 1"))).scalar_one() == 1
    redis_ok = bool(await redis.ping())  # pyright: ignore[reportUnknownMemberType] -- the library's own type hints are incomplete
    if not (database and redis_ok):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthStatus(
        status="ok" if database and redis_ok else "degraded", database=database, redis=redis_ok
    )
