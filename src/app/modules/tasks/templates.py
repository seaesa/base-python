"""Copy of the task emails, per locale. Layout and escaping live in `app/core/templates/`."""

from dataclasses import dataclass

from app.core.mail import EmailContent, RenderedEmail, render_email
from app.shared.locale import Locale


@dataclass(frozen=True, slots=True)
class _DueSoon:
    subject: str
    greeting: str
    intro: str
    action_label: str
    footer: str


_DUE_SOON: dict[Locale, _DueSoon] = {
    "en": _DueSoon(
        subject="Due soon: {title}",
        greeting="Hi,",
        intro="Your task “{title}” is due within a day.",
        action_label="Open the task",
        footer="You get this email once per due date.",
    ),
    "vi": _DueSoon(
        subject="Sắp đến hạn: {title}",
        greeting="Chào bạn,",
        intro="Công việc “{title}” sẽ đến hạn trong vòng một ngày.",
        action_label="Mở công việc",
        footer="Bạn nhận email này một lần cho mỗi hạn chót.",
    ),
}


def due_soon_email(title: str, link: str, locale: Locale) -> RenderedEmail:
    copy = _DUE_SOON[locale]
    return render_email(
        EmailContent(
            locale=locale,
            subject=copy.subject.format(title=title),
            greeting=copy.greeting,
            intro=(copy.intro.format(title=title),),
            action_label=copy.action_label,
            action_url=link,
            footer=copy.footer,
        )
    )
