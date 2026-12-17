"""Accounts are created by an administrator; the new user sets a password from an email."""

import pytest
from dishka import AsyncContainer
from httpx import AsyncClient

from app.core.mail import OutboxEmailSender
from app.shared.permissions import Role
from tests.support.auth import grant


@pytest.fixture
async def admin(auth_client: AsyncClient, container: AsyncContainer) -> AsyncClient:
    await grant(container, "jane@example.com", Role.ADMIN)
    return auth_client


async def test_an_invited_user_gets_a_set_password_email(
    admin: AsyncClient, outbox: OutboxEmailSender
) -> None:
    response = await admin.post(
        "/users",
        json={"email": "bob@example.com", "fullName": "Bob", "role": "manager"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["role"] == "manager"
    assert any(m.to == "bob@example.com" and "token=" in m.text for m in outbox.messages)
    listed = (await admin.get("/users", params={"role": "manager", "pageSize": 20})).json()
    assert (listed["total"], listed["items"][0]["email"]) == (1, "bob@example.com")


async def test_an_admin_deactivates_a_user(admin: AsyncClient) -> None:
    created = await admin.post(
        "/users", json={"email": "bob@example.com", "fullName": "Bob", "role": "member"}
    )
    user_id = created.json()["id"]

    response = await admin.patch(f"/users/{user_id}", json={"isActive": False})

    assert response.status_code == 200, response.text
    assert response.json()["isActive"] is False


async def test_each_user_is_listed_under_exactly_one_access_state(admin: AsyncClient) -> None:
    for email in ("bob@example.com", "carol@example.com"):
        await admin.post("/users", json={"email": email, "fullName": "X", "role": "member"})
    carol = (await admin.get("/users", params={"q": "carol"})).json()["items"][0]
    await admin.patch(f"/users/{carol['id']}", json={"isActive": False})

    async def emails(**params: str) -> set[str]:
        page = (await admin.get("/users", params=params)).json()
        return {user["email"] for user in page["items"]}

    listed = {access: await emails(access=access) for access in ("active", "invited", "locked")}

    # Jane has signed in; Bob was invited and never has; Carol was locked.
    assert listed == {
        "active": {"jane@example.com"},
        "invited": {"bob@example.com"},
        "locked": {"carol@example.com"},
    }
    assert set().union(*listed.values()) == await emails()


async def test_admins_cannot_lock_themselves_out(admin: AsyncClient) -> None:
    me = (await admin.get("/users/me")).json()

    demoted = await admin.patch(f"/users/{me['id']}", json={"role": "member"})
    deactivated = await admin.patch(f"/users/{me['id']}", json={"isActive": False})

    assert demoted.status_code == deactivated.status_code == 403
    assert demoted.json()["code"] == "own_access_required"


async def test_only_admins_manage_users(
    auth_client: AsyncClient, container: AsyncContainer
) -> None:
    await grant(container, "jane@example.com", Role.MANAGER)

    response = await auth_client.post(
        "/users", json={"email": "bob@example.com", "fullName": "Bob", "role": "member"}
    )

    assert response.status_code == 403
