import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import EmailStr, Field

from app.shared.pagination import PageParams
from app.shared.permissions import Permission, Role
from app.shared.schemas import NotNull, Schema


class UserRead(Schema):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    is_active: bool
    email_verified: bool
    last_seen_at: datetime | None
    role: Role | None
    permissions: list[Permission]
    created_at: datetime


class UserCreate(Schema):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(Schema):
    full_name: NotNull[str] = Field(default=None, min_length=1, max_length=255)


class Access(StrEnum):
    """Whether a person can sign in: invited until their first sign-in, locked by an admin."""

    ACTIVE = "active"
    INVITED = "invited"
    LOCKED = "locked"


class UserFilter(PageParams):
    q: str | None = Field(default=None, min_length=2, max_length=100)
    role: Role | None = None
    access: Access | None = None


class UserInvite(Schema):
    """An account an administrator opens; the person sets their own password from the email."""

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    role: Role


class UserAdminUpdate(Schema):
    full_name: NotNull[str] = Field(default=None, min_length=1, max_length=255)
    role: NotNull[Role] = None
    is_active: NotNull[bool] = None
