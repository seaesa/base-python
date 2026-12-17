"""Accounts for tests: register, verify, sign in, grant roles.

Plain functions as well as fixtures, because `test_realtime` runs a real uvicorn app with its
own container and needs the same flow against a different base URL.
"""

import re
from typing import Any

from dishka import AsyncContainer
from httpx import AsyncClient

from app.core.mail import EmailMessage, OutboxEmailSender
from app.modules.users.service import UserService
from app.shared.permissions import Role

PASSWORD = "secret123"
_TOKEN_RE = re.compile(r"token=([A-Za-z0-9._\-]+)")


def bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def token_from(message: EmailMessage) -> str:
    """The token a verification or reset email links to."""
    match = _TOKEN_RE.search(message.text)
    assert match is not None, message.text
    return match.group(1)


async def register(
    client: AsyncClient,
    email: str,
    *,
    full_name: str = "Test User",
    prefix: str = "",
    password: str = PASSWORD,
) -> dict[str, Any]:
    """Open an account (not yet verified) and return its token pair."""
    response = await client.post(
        f"{prefix}/auth/register",
        json={"email": email, "fullName": full_name, "password": password},
    )
    assert response.status_code == 201, response.text
    tokens: dict[str, Any] = response.json()
    return tokens


async def grant(container: AsyncContainer, email: str, role: Role | None) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.get_by_email(email)
        assert user is not None
        await users.set_role(user, role)


async def register_verified(
    client: AsyncClient,
    outbox: OutboxEmailSender,
    email: str,
    *,
    full_name: str = "Test User",
    prefix: str = "",
    password: str = PASSWORD,
) -> dict[str, Any]:
    """Register, confirm the address through the emailed token, return the token pair.

    Business endpoints require a verified address, so almost every test needs this.
    """
    tokens = await register(client, email, full_name=full_name, prefix=prefix, password=password)
    message = next(m for m in outbox.messages if m.to == email and "/verify-email?token=" in m.text)
    verified = await client.post(f"{prefix}/auth/verify-email", json={"token": token_from(message)})
    assert verified.status_code == 204, verified.text
    return tokens
