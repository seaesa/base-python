from collections.abc import AsyncIterator

from dishka import AsyncContainer, Provider, Scope, from_context, make_async_container, provide  # pyright: ignore[reportUnknownVariableType] -- dishka's `provide` overloads are partly untyped
from dishka.integrations.fastapi import FastapiProvider
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.database import create_engine, create_session_factory
from app.core.mail import EmailSender, create_email_sender
from app.core.rate_limit import RateLimiter
from app.core.security import TokenEncoder
from app.core.storage import ObjectStorage, S3ObjectStorage
from app.modules import MODULE_PROVIDERS


class InfrastructureProvider(Provider):
    # Created in create_app, which needs them before the container exists.
    settings = from_context(provides=Settings, scope=Scope.APP)
    tokens = from_context(provides=TokenEncoder, scope=Scope.APP)

    @provide(scope=Scope.APP)
    async def engine(self, settings: Settings) -> AsyncIterator[AsyncEngine]:
        engine = create_engine(settings)
        yield engine
        await engine.dispose()

    @provide(scope=Scope.APP)
    def session_factory(self, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
        return create_session_factory(engine)

    @provide(scope=Scope.REQUEST)
    async def session(
        self, factory: async_sessionmaker[AsyncSession]
    ) -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    @provide(scope=Scope.APP)
    async def redis(self, settings: Settings) -> AsyncIterator[Redis]:
        client = Redis.from_url(str(settings.redis_url), decode_responses=True)  # pyright: ignore[reportUnknownMemberType] -- the library's own type hints are incomplete
        yield client
        await client.aclose()

    @provide(scope=Scope.APP)
    def email_sender(self, settings: Settings) -> EmailSender:
        return create_email_sender(settings)

    @provide(scope=Scope.APP)
    def object_storage(self, settings: Settings) -> ObjectStorage:
        return S3ObjectStorage(settings)

    @provide(scope=Scope.APP)
    def rate_limiter(self, redis: Redis) -> RateLimiter:
        return RateLimiter(redis)


def create_container(settings: Settings, tokens: TokenEncoder) -> AsyncContainer:
    return make_async_container(
        InfrastructureProvider(),
        *(provider() for provider in MODULE_PROVIDERS),
        FastapiProvider(),
        context={Settings: settings, TokenEncoder: tokens},
    )
