import uuid
from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, Path, Query, status

from app.core.rate_limit import rate_limit
from app.modules.auth.dependencies import CurrentUser, require_permission
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    EmailRequest,
    LoginRequest,
    RefreshRequest,
    ResetPasswordRequest,
    TokenPair,
    VerifyEmailRequest,
)
from app.modules.auth.service import AuthService
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate, UserInvite, UserRead
from app.modules.users.service import UserService
from app.shared.locale import RequestLocale
from app.shared.permissions import Permission

router = APIRouter(prefix="/auth", tags=["auth"], route_class=DishkaRoute)
# Invites and password emails need auth's tokens, so these two `/users` routes live here: no module cycle.
accounts_router = APIRouter(prefix="/users", tags=["users"], route_class=DishkaRoute)

UserId = Annotated[uuid.UUID, Path(alias="userId")]
CanManage = Annotated[User, require_permission(Permission.USERS_MANAGE)]


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register"))],
)
async def register(
    data: UserCreate,
    auth: FromDishka[AuthService],
    locale: RequestLocale,
) -> TokenPair:
    return await auth.register(data, locale)


# Per email against guessing one password; per IP against trying a few on every account.
@router.post(
    "/login",
    dependencies=[Depends(rate_limit("login", by_email=True)), Depends(rate_limit("login_ip"))],
)
async def login(data: LoginRequest, auth: FromDishka[AuthService]) -> TokenPair:
    return await auth.login(data)


@router.post("/refresh")
async def refresh_token(data: RefreshRequest, auth: FromDishka[AuthService]) -> TokenPair:
    return await auth.refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: RefreshRequest,
    auth: FromDishka[AuthService],
    all_devices: Annotated[bool, Query(alias="allDevices")] = False,
) -> None:
    await auth.logout(data.refresh_token, all_devices=all_devices)


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(data: VerifyEmailRequest, auth: FromDishka[AuthService]) -> None:
    await auth.verify_email(data.token)


@router.post(
    "/resend-verification",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("email", by_email=True))],
)
async def resend_verification(
    data: EmailRequest,
    auth: FromDishka[AuthService],
    locale: RequestLocale,
) -> None:
    await auth.resend_verification(data.email, locale)


@router.post(
    "/forgot-password",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("email", by_email=True))],
)
async def forgot_password(
    data: EmailRequest,
    auth: FromDishka[AuthService],
    locale: RequestLocale,
) -> None:
    await auth.forgot_password(data.email, locale)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(data: ResetPasswordRequest, auth: FromDishka[AuthService]) -> None:
    await auth.reset_password(data.token, data.password)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: ChangePasswordRequest, user: CurrentUser, auth: FromDishka[AuthService]
) -> None:
    await auth.change_password(user, data.current_password, data.new_password)


@accounts_router.post("", status_code=status.HTTP_201_CREATED)
async def invite_user(
    data: UserInvite,
    _: CanManage,
    service: FromDishka[UserService],
    auth: FromDishka[AuthService],
    locale: RequestLocale,
) -> UserRead:
    """Open an account and email the person a link to set their password."""
    user = await service.invite(data)
    await auth.forgot_password(user.email, locale)
    return UserRead.model_validate(user)


@accounts_router.post("/{userId}/password-email", status_code=status.HTTP_204_NO_CONTENT)
async def send_user_password_email(
    user_id: UserId,
    _: CanManage,
    service: FromDishka[UserService],
    auth: FromDishka[AuthService],
    locale: RequestLocale,
) -> None:
    """Send the set-password link again (lost email, forgotten password)."""
    user = await service.get(user_id)
    if user is not None:
        await auth.forgot_password(user.email, locale)
