from dishka import Provider, Scope, provide  # pyright: ignore[reportUnknownVariableType] -- dishka's `provide` overloads are partly untyped

from app.modules.files.repository import FileRepository
from app.modules.files.service import FileService


class FilesProvider(Provider):
    scope = Scope.REQUEST

    repository = provide(FileRepository)
    service = provide(FileService)
