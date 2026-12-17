"""Stored files are immutable and content-addressed, against a real S3 bucket."""

import hashlib
import uuid
from urllib.parse import unquote

import httpx
from dishka import AsyncContainer

from app.core.config import Settings
from app.core.storage import ObjectStorage, S3ObjectStorage


async def test_same_bytes_are_stored_once(container: AsyncContainer) -> None:
    storage = await container.get(ObjectStorage)
    data = f"report {uuid.uuid4()}".encode()

    first = await storage.put(data, "application/pdf", "a.pdf")
    again = await storage.put(data, "application/pdf", "a.pdf")

    assert first.key == f"sha256/{hashlib.sha256(data).hexdigest()}"
    assert first.is_new
    assert not again.is_new
    assert again.key == first.key
    assert await storage.get(first.key) == data


async def test_a_stored_file_carries_the_name_it_was_filed_under(
    container: AsyncContainer,
) -> None:
    settings = await container.get(Settings)
    storage = S3ObjectStorage(settings)
    data = f"annex {uuid.uuid4()}".encode()
    path = "customers/SUPRA/PHỤ LỤC 02.19.pdf"

    stored = await storage.put(data, "application/pdf", path)
    head = storage._client.head_object(Bucket=settings.storage_bucket, Key=stored.key)

    assert unquote(head["Metadata"]["source-path"]) == path
    assert "filename*=UTF-8''PH%E1%BB%A4" in head["ContentDisposition"]


async def test_download_url_serves_the_file(container: AsyncContainer) -> None:
    storage = await container.get(ObjectStorage)
    data = f"addendum {uuid.uuid4()}".encode()
    stored = await storage.put(data, "application/pdf", "a.pdf")

    url = await storage.download_url(stored.key, "report é.pdf")
    async with httpx.AsyncClient() as client:
        response = await client.get(url)

    assert response.status_code == 200
    assert response.content == data
    assert "filename*=UTF-8''report%20%C3%A9.pdf" in response.headers["content-disposition"]


async def test_download_url_is_signed_for_the_public_address(container: AsyncContainer) -> None:
    settings = (await container.get(Settings)).model_copy(
        update={"storage_public_url": "http://files.example.test:9100"}
    )
    url = await S3ObjectStorage(settings).download_url("sha256/abc", "a.pdf")

    assert url.startswith("http://files.example.test:9100/")


async def test_the_bucket_answers_cors_for_the_web_origins(container: AsyncContainer) -> None:
    settings = await container.get(Settings)
    storage = S3ObjectStorage(settings)
    stored = await storage.put(b"%PDF-1.4 cors", "application/pdf", "a.pdf")
    url = await storage.download_url(stored.key, "a.pdf")

    origin = settings.cors_origins[0]
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers={"Origin": origin, "Range": "bytes=0-3"})

    assert response.headers["access-control-allow-origin"] == origin
