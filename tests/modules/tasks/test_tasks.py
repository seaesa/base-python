"""Tasks: each person sees and edits their own; a manager reads everyone's but edits none."""

from datetime import UTC, datetime, timedelta

from dishka import AsyncContainer
from httpx import AsyncClient

from app.core.mail import OutboxEmailSender
from app.modules.tasks.service import TaskService
from app.shared.permissions import Role
from tests.support.auth import bearer, grant, register_verified


async def _other(client: AsyncClient, outbox: OutboxEmailSender) -> dict[str, str]:
    return bearer(await register_verified(client, outbox, "bob@example.com", full_name="Bob"))


async def test_create_list_update_delete(auth_client: AsyncClient) -> None:
    created = await auth_client.post("/tasks", json={"title": "Write report"})
    assert created.status_code == 201
    task = created.json()
    assert task["status"] == "todo"

    done = await auth_client.patch(f"/tasks/{task['id']}", json={"status": "done"})
    assert done.json()["status"] == "done"

    listed = (await auth_client.get("/tasks", params={"status": "done"})).json()
    assert [t["id"] for t in listed["items"]] == [task["id"]]
    assert listed["total"] == 1

    assert (await auth_client.delete(f"/tasks/{task['id']}")).status_code == 204
    assert (await auth_client.get(f"/tasks/{task['id']}")).status_code == 404


async def test_search_and_pages(auth_client: AsyncClient) -> None:
    for title in ("alpha one", "alpha two", "beta"):
        await auth_client.post("/tasks", json={"title": title})

    page = (await auth_client.get("/tasks", params={"q": "alpha", "pageSize": 1})).json()

    assert page["total"] == 2
    assert len(page["items"]) == 1


async def test_null_is_refused_for_a_required_field(auth_client: AsyncClient) -> None:
    task = (await auth_client.post("/tasks", json={"title": "x"})).json()

    response = await auth_client.patch(f"/tasks/{task['id']}", json={"title": None})

    assert response.status_code == 422


async def test_someone_elses_task_is_not_found(
    auth_client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    task = (await auth_client.post("/tasks", json={"title": "private"})).json()
    bob = await _other(auth_client, outbox)

    assert (await auth_client.get(f"/tasks/{task['id']}", headers=bob)).status_code == 404
    listed = (await auth_client.get("/tasks", headers=bob)).json()
    assert listed["items"] == []


async def test_a_manager_reads_but_cannot_edit(
    auth_client: AsyncClient, outbox: OutboxEmailSender, container: AsyncContainer
) -> None:
    task = (await auth_client.post("/tasks", json={"title": "shared"})).json()
    bob = await _other(auth_client, outbox)
    await grant(container, "bob@example.com", Role.MANAGER)

    read = await auth_client.get(f"/tasks/{task['id']}", headers=bob)
    edit = await auth_client.patch(f"/tasks/{task['id']}", json={"title": "y"}, headers=bob)

    assert read.status_code == 200
    assert edit.status_code == 404


async def test_a_due_task_is_reminded_once(
    auth_client: AsyncClient, outbox: OutboxEmailSender, container: AsyncContainer
) -> None:
    due = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    await auth_client.post("/tasks", json={"title": "Pay invoice", "dueAt": due})
    await auth_client.post("/tasks", json={"title": "Later", "dueAt": "2099-01-01T00:00:00Z"})

    async with container() as request:
        first = await (await request.get(TaskService)).remind_due()
    async with container() as request:
        again = await (await request.get(TaskService)).remind_due()

    assert (first, again) == (1, 0)
    assert any("Pay invoice" in m.text for m in outbox.messages if m.to == "jane@example.com")
