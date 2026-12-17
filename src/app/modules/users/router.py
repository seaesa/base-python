import uuid
from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Path, Query

from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.users.models import User
from app.modules.users.schemas import (
    UserAdminUpdate,
    UserFilter,
    UserRead,
    UserUpdate,
)
from app.modules.users.service import UserService
from app.shared.permissions import Permission
from app.shared.schemas import Page

UserId = Annotated[uuid.UUID, Path(alias="userId")]
CanManage = Annotated[User, require_permission(Permission.USERS_MANAGE)]

router = APIRouter(prefix="/users", tags=["users"], route_class=DishkaRoute)


@router.get("")
async def list_users(
    params: Annotated[UserFilter, Query()],
    _: Annotated[User, require_permission(Permission.USERS_READ)],
    service: FromDishka[UserService],
) -> Page[UserRead]:
    return await service.list(params)


@router.get("/me")
async def get_me(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


@router.patch("/me")
async def update_me(
    data: UserUpdate, user: CurrentUser, service: FromDishka[UserService]
) -> UserRead:
    return UserRead.model_validate(await service.update(user, data))


@router.patch("/{userId}")
async def administer_user(
    user_id: UserId, data: UserAdminUpdate, admin: CanManage, service: FromDishka[UserService]
) -> UserRead:
    return UserRead.model_validate(await service.administer(user_id, data, admin))
