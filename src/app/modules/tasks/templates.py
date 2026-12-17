"""Email copy for the tasks module."""

from html import escape

from app.core.mail import EmailTemplate


def due_soon_email(title: str, link: str) -> EmailTemplate:
    # shortcut: English only, the user has no stored language; add `User.locale` when needed.
    return EmailTemplate(
        subject=f"Due soon: {title}",
        text=f"Your task “{title}” is due within a day.\n\n{link}",
        html=f'<p>Your task <a href="{escape(link)}">{escape(title)}</a> is due within a day.</p>',
    )
