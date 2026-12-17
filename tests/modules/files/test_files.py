"""Uploads are checked for size and type; only the owner gets a download link."""

import httpx
from httpx import AsyncClient

from app.core.mail import OutboxEmailSender
from tests.support.auth import bearer, register_verified


async def test_upload_and_download(auth_client: AsyncClient) -> None:
    uploaded = await auth_client.post(
        "/files", files={"file": ("notes.txt", b"hello", "text/plain")}
    )
    assert uploaded.status_code == 201, uploaded.text
    record = uploaded.json()
    assert (record["name"], record["size"]) == ("notes.txt", 5)

    link = (await auth_client.get(f"/files/{record['id']}/download")).json()["url"]
    async with httpx.AsyncClient() as s3:
        assert (await s3.get(link)).content == b"hello"


async def test_a_type_outside_the_list_is_refused(auth_client: AsyncClient) -> None:
    response = await auth_client.post(
        "/files", files={"file": ("page.html", b"<script>", "text/html")}
    )

    assert response.status_code == 415
    assert response.json()["code"] == "file_type_not_allowed"


async def test_someone_elses_file_is_not_found(
    auth_client: AsyncClient, outbox: OutboxEmailSender
) -> None:
    record = (
        await auth_client.post("/files", files={"file": ("a.txt", b"a", "text/plain")})
    ).json()
    bob = bearer(await register_verified(auth_client, outbox, "bob@example.com"))

    response = await auth_client.get(f"/files/{record['id']}/download", headers=bob)

    assert response.status_code == 404
