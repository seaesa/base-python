"""Business endpoints stay closed until the address is confirmed (soft gate)."""

from httpx import AsyncClient

from app.core.mail import OutboxEmailSender
from tests.support.auth import bearer, register, token_from


async def _register(client: AsyncClient) -> dict[str, str]:
    return await register(client, "gated@example.com", full_name="Gated")


async def test_unverified_user_is_blocked_from_business_endpoints(
    client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    tokens = await _register(client)

    response = await client.get("/tasks", headers=bearer(tokens))

    assert response.status_code == 403, response.text
    assert response.json()["code"] == "email_not_verified"


async def test_unverified_user_can_still_read_their_profile(
    client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    tokens = await _register(client)

    response = await client.get("/users/me", headers=bearer(tokens))

    assert response.status_code == 200
    assert response.json()["emailVerified"] is False


async def test_verifying_unlocks_business_endpoints(
    client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    tokens = await _register(client)
    message = next(m for m in outbox.messages if "/verify-email?token=" in m.text)
    await client.post("/auth/verify-email", json={"token": token_from(message)})
    response = await client.get("/tasks", headers=bearer(tokens))

    assert response.status_code == 200
    assert response.json()["items"] == []
