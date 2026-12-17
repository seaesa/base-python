from app.modules.files.models import StoredFile
from app.shared.repository import BaseRepository


class FileRepository(BaseRepository[StoredFile]):
    model = StoredFile
