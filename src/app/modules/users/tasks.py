"""The email task needs only the configured sender, so it builds no container: that keeps
services that queue email free of an import cycle through the worker container."""

import aiosmtplib
import structlog

from app.core.config import get_settings
from app.core.mail import EmailMessage, create_email_sender
from app.core.run_coroutine import run_coroutine
from app.worker import celery_app

logger = structlog.get_logger(__name__)


@celery_app.task(
    autoretry_for=(OSError, aiosmtplib.SMTPException), retry_backoff=True, max_retries=5
)
def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    """Deliver one transactional email; the transport comes from `EMAIL_BACKEND`."""
    message = EmailMessage(to=to, subject=subject, text=text, html=html)
    sender = create_email_sender(get_settings())
    run_coroutine(lambda: sender.send(message))
    logger.info("email_sent", to=to, subject=subject)
