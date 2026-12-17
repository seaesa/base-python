"""Every route that names a record refuses anyone but its owner, including routes added later."""

import re
from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.mail import OutboxEmailSender
from tests.support.auth import bearer, register_verified

type Fixture = Callable[[AsyncClient], Awaitable[str]]


async def _task(owner: AsyncClient) -> str:
    return str((await owner.post("/tasks", json={"title": "Mine"})).json()["id"])


async def _file(owner: AsyncClient) -> str:
    uploaded = await owner.post("/files", files={"file": ("mine.txt", b"mine", "text/plain")})
    return str(uploaded.json()["id"])


async def _user(owner: AsyncClient) -> str:
    return str((await owner.get("/users/me")).json()["id"])


# How to make a record of each kind for its owner. A new `{param}` with no entry fails the test.
FIXTURES: dict[str, Fixture] = {"taskId": _task, "fileId": _file, "userId": _user}
REFUSED = {403, 404}


async def test_another_user_is_refused_every_record_route(
    api_app: FastAPI, auth_client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    other = bearer(await register_verified(auth_client, outbox, "other@example.com"))
    prefix = get_settings().api_prefix
    leaks: list[str] = []
    for path, operations in api_app.openapi()["paths"].items():
        names = re.findall(r"{(\w+)}", path)
        if not names:
            continue
        url = path.removeprefix(prefix)
        for name in names:
            assert name in FIXTURES, f"Add a fixture for {{{name}}} ({path}) to FIXTURES"
            url = url.replace(f"{{{name}}}", await FIXTURES[name](auth_client))
        for method in operations:
            response = await auth_client.request(method, url, headers=other, json={})
            if response.status_code not in REFUSED:
                leaks.append(f"{method.upper()} {path}: {response.status_code}")
    assert not leaks, "Another user reached a record:\n" + "\n".join(leaks)
