from collections.abc import Sequence

from sqlalchemy import ColumnElement, func

from app.modules.users.models import User
from app.modules.users.schemas import Access, UserFilter
from app.shared.repository import BaseRepository


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# The same three states as the access badge in the user table.
_ACCESS_FILTERS: dict[Access, tuple[ColumnElement[bool], ...]] = {
    Access.ACTIVE: (User.is_active.is_(True), User.last_seen_at.is_not(None)),
    Access.INVITED: (User.is_active.is_(True), User.last_seen_at.is_(None)),
    Access.LOCKED: (User.is_active.is_(False),),
}


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        return await self.find_one(User.email == email.lower())

    async def list_page(self, params: UserFilter) -> tuple[Sequence[User], int]:
        filters: list[ColumnElement[bool]] = []
        if params.q:
            needle = f"%{_escape_like(params.q.lower())}%"
            filters.append(func.lower(User.full_name + " " + User.email).like(needle, escape="\\"))
        if params.role is not None:
            filters.append(User.role == params.role)
        if params.access is not None:
            filters.extend(_ACCESS_FILTERS[params.access])
        return await self.page(
            self._select(*filters), [User.full_name, User.id], params.offset, params.page_size
        )
