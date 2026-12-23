"""Verification and reset emails travel through the task queue, never inline in the request."""

from typing import Any

import pytest
from httpx import AsyncClient
from taskiq.schedule_sources import LabelScheduleSource

from app.broker import broker
from app.core.mail import EmailMessage, OutboxEmailSender
from app.modules.tasks.tasks import remind_due_tasks
from app.modules.users.tasks import send_email
from tests.support.auth import register_verified


@pytest.fixture
def dispatched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Recipients of every queued email; the test broker runs each task inside the request."""
    recipients: list[str] = []
    queue = send_email.kiq

    async def record(to: str, *args: Any, **kwargs: Any) -> Any:
        recipients.append(to)
        return await queue(to, *args, **kwargs)

    monkeypatch.setattr(send_email, "kiq", record)
    return recipients


async def test_a_failed_delivery_is_retried(
    monkeypatch: pytest.MonkeyPatch, outbox: OutboxEmailSender
) -> None:
    deliver = OutboxEmailSender.send
    calls: list[EmailMessage] = []

    async def flaky(self: OutboxEmailSender, message: EmailMessage) -> None:
        calls.append(message)
        if len(calls) == 1:
            raise ConnectionRefusedError
        await deliver(self, message)

    monkeypatch.setattr(OutboxEmailSender, "send", flaky)

    await send_email.kiq("retry@example.com", "Subject", "Body")

    assert len(calls) == 2
    assert [m.to for m in outbox.messages] == ["retry@example.com"]


async def test_the_scheduler_queues_reminders_every_hour() -> None:
    source = LabelScheduleSource(broker)
    await source.startup()

    schedules = await source.get_schedules()

    assert [(s.task_name, s.cron) for s in schedules] == [(remind_due_tasks.task_name, "0 * * * *")]


async def test_register_dispatches_one_verification_email(
    client: AsyncClient, outbox: OutboxEmailSender, dispatched: list[str]
) -> None:
    response = await client.post(
        "/auth/register",
        json={"email": "queued@example.com", "fullName": "Queued", "password": "secret123"},
    )

    assert response.status_code == 201
    assert dispatched == ["queued@example.com"]
    assert [m.to for m in outbox.messages] == ["queued@example.com"]
    assert "/verify-email?token=" in outbox.messages[0].text


async def test_forgot_password_dispatches_one_reset_email(
    client: AsyncClient, outbox: OutboxEmailSender, dispatched: list[str]
) -> None:
    await register_verified(client, outbox, "reset@example.com")
    outbox.clear()
    dispatched.clear()

    response = await client.post("/auth/forgot-password", json={"email": "reset@example.com"})

    assert response.status_code == 204
    assert dispatched == ["reset@example.com"]
    assert [m.to for m in outbox.messages] == ["reset@example.com"]
    assert "/reset-password?token=" in outbox.messages[0].text
