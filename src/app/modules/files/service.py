import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.core.storage import ObjectStorage
from app.modules.files.models import StoredFile
from app.modules.files.repository import FileRepository
from app.modules.users.models import User
from app.shared.schemas import ErrorCode

# What a browser may upload. Anything else (HTML, SVG, scripts) could run from the bucket's origin.
ALLOWED_TYPES = frozenset(
    {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
        "text/plain",
        "text/csv",
    }
)


class FileTooLargeError(AppError):
    status_code = 413
    code = ErrorCode.FILE_TOO_LARGE
    message = "File is too large"


class FileTypeNotAllowedError(AppError):
    status_code = 415
    code = ErrorCode.FILE_TYPE_NOT_ALLOWED
    message = "File type is not allowed"


class FileService:
    def __init__(
        self,
        session: AsyncSession,
        files: FileRepository,
        storage: ObjectStorage,
        settings: Settings,
    ) -> None:
        self.session = session
        self.files = files
        self.storage = storage
        self.settings = settings

    async def upload(self, data: bytes, name: str, content_type: str, owner: User) -> StoredFile:
        if len(data) > self.settings.max_upload_bytes:
            raise FileTooLargeError(field="file")
        if content_type not in ALLOWED_TYPES:
            raise FileTypeNotAllowedError(field="file")
        stored = await self.storage.put(data, content_type, name)
        record = await self.files.create(
            owner_id=owner.id,
            name=name,
            content_type=content_type,
            size=stored.size,
            storage_key=stored.key,
        )
        await self.session.commit()
        return record

    async def download_url(self, file_id: uuid.UUID, owner: User) -> str:
        record = await self.files.get(file_id)
        if record is None or record.owner_id != owner.id:
            raise NotFoundError("File not found")
        return await self.storage.download_url(record.storage_key, record.name)
