from dishka import Provider, Scope, provide  # pyright: ignore[reportUnknownVariableType] -- dishka's `provide` overloads are partly untyped

from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService


class UsersProvider(Provider):
    scope = Scope.REQUEST

    repository = provide(UserRepository)
    service = provide(UserService)
