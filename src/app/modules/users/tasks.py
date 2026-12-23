"""Background tasks. Tasks stay thin: dependencies come from the worker container."""

import aiosmtplib
import stamina
import structlog
from dishka import AsyncContainer

from app.broker import WorkerContainer, broker
from app.core.mail import EmailMessage, EmailSender

logger = structlog.get_logger(__name__)


@broker.task
async def send_email(
    to: str,
    subject: str,
    text: str,
    html: str | None = None,
    container: AsyncContainer = WorkerContainer,
) -> None:
    """Deliver one transactional email; the transport comes from `EMAIL_BACKEND`."""
    message = EmailMessage(to=to, subject=subject, text=text, html=html)
    async with container() as scope:
        sender = await scope.get(EmailSender)
        # Backoff runs inside the task: the worker is async, so waiting blocks no other task.
        async for attempt in stamina.retry_context(
            on=(OSError, aiosmtplib.SMTPException), attempts=5
        ):
            with attempt:
                await sender.send(message)
    logger.info("email_sent", to=to, subject=subject)
