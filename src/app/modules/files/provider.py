from dishka import Provider, Scope, provide

from app.modules.files.repository import FileRepository
from app.modules.files.service import FileService


class FilesProvider(Provider):
    scope = Scope.REQUEST

    repository = provide(FileRepository)
    service = provide(FileService)
