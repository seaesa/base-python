"""Access is granted by permission: a user without a role has none, admins can list users."""

from dishka import AsyncContainer
from httpx import AsyncClient
from hypothesis import given
from hypothesis import strategies as st

from app.modules.users.service import UserService
from app.shared.permissions import Permission, Role, has_permission, permissions_for


async def _grant(container: AsyncContainer, email: str, role: Role) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.get_by_email(email)
        assert user is not None
        await users.set_role(user, role)


async def test_new_accounts_are_members(auth_client: AsyncClient) -> None:
    me = (await auth_client.get("/users/me")).json()
    assert me["role"] == "member"
    assert me["permissions"] == ["tasks:write"]

    response = await auth_client.get("/users")
    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


async def test_users_without_a_role_have_no_permissions(
    auth_client: AsyncClient, container: AsyncContainer
) -> None:
    async with container() as request:
        users = await request.get(UserService)
        user = await users.get_by_email("jane@example.com")
        assert user is not None
        await users.set_role(user, None)

    me = (await auth_client.get("/users/me")).json()
    assert me["role"] is None
    assert me["permissions"] == []


async def test_admins_can_list_users(auth_client: AsyncClient, container: AsyncContainer) -> None:
    await _grant(container, "jane@example.com", Role.ADMIN)

    me = (await auth_client.get("/users/me")).json()
    assert "users:read" in me["permissions"]

    response = await auth_client.get("/users")
    assert response.status_code == 200
    assert [user["email"] for user in response.json()["items"]] == ["jane@example.com"]


async def test_roles_inherit_admin_manager_member(
    auth_client: AsyncClient, container: AsyncContainer
) -> None:
    await _grant(container, "jane@example.com", Role.MANAGER)
    manager = set((await auth_client.get("/users/me")).json()["permissions"])
    assert manager == {"tasks:write", "tasks:read-all"}
    assert (await auth_client.get("/users")).status_code == 403

    await _grant(container, "jane@example.com", Role.ADMIN)
    admin = set((await auth_client.get("/users/me")).json()["permissions"])
    assert admin == {str(p) for p in Permission}


def test_the_policy_grants_only_known_permissions_and_each_one_to_someone() -> None:
    granted = set().union(*(permissions_for(role) for role in Role))
    assert granted == set(Permission)


@given(role=st.sampled_from(Role), permission=st.sampled_from(Permission))
def test_a_role_is_allowed_exactly_what_it_lists(role: Role, permission: Permission) -> None:
    assert has_permission(role, permission) == (permission in permissions_for(role))


@given(permission=st.sampled_from(Permission))
def test_each_role_inherits_the_one_below(permission: Permission) -> None:
    ladder = (Role.MEMBER, Role.MANAGER, Role.ADMIN)
    granted = [has_permission(role, permission) for role in ladder]
    assert granted == sorted(granted), f"{permission} is lost going up {ladder}"
