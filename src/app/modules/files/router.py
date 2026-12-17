import uuid
from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Path, UploadFile, status

from app.modules.auth.dependencies import CurrentVerifiedUser
from app.modules.files.schemas import FileDownload, FileRead
from app.modules.files.service import FileService
from app.shared.schemas import ErrorResponse

FileId = Annotated[uuid.UUID, Path(alias="fileId")]

router = APIRouter(
    prefix="/files",
    tags=["files"],
    route_class=DishkaRoute,
    responses={
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {"model": ErrorResponse},
    },
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile, user: CurrentVerifiedUser, service: FromDishka[FileService]
) -> FileRead:
    # shortcut: the body is read into memory (capped by MAX_UPLOAD_BYTES); switch to presigned
    # PUT uploads straight to the bucket when files grow past a few tens of MB.
    data = await file.read()
    record = await service.upload(
        data, file.filename or "file", file.content_type or "application/octet-stream", user
    )
    return FileRead.model_validate(record)


@router.get("/{fileId}/download")
async def download_file(
    file_id: FileId, user: CurrentVerifiedUser, service: FromDishka[FileService]
) -> FileDownload:
    return FileDownload(url=await service.download_url(file_id, user))
