import uuid
from datetime import datetime

from app.shared.schemas import Schema


class FileRead(Schema):
    id: uuid.UUID
    name: str
    content_type: str
    size: int
    created_at: datetime


class FileDownload(Schema):
    """A short-lived signed link straight to the bucket; the API never streams the bytes."""

    url: str
