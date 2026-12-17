from dishka import Provider, Scope, provide  # pyright: ignore[reportUnknownVariableType] -- dishka's `provide` overloads are partly untyped

from app.modules.auth.service import AuthService


class AuthProvider(Provider):
    scope = Scope.REQUEST

    service = provide(AuthService)
