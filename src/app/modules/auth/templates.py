"""Copy of the account emails, per locale. Layout and escaping live in `app/core/templates/`."""

from dataclasses import dataclass

from app.core.mail import EmailContent, RenderedEmail, render_email
from app.shared.locale import Locale


@dataclass(frozen=True, slots=True)
class _Copy:
    subject: str
    greeting: str
    intro: tuple[str, ...]
    action_label: str
    code_hint: str
    footer: str


_VERIFY: dict[Locale, _Copy] = {
    "en": _Copy(
        subject="Confirm your email address",
        greeting="Hi,",
        intro=("Confirm your email address to finish setting up your account.",),
        action_label="Confirm your email address",
        code_hint="Or paste this code in the app:",
        footer="If you did not create an account, you can ignore this email.",
    ),
    "vi": _Copy(
        subject="Xác nhận địa chỉ email của bạn",
        greeting="Chào bạn,",
        intro=("Hãy xác nhận địa chỉ email để hoàn tất việc tạo tài khoản.",),
        action_label="Xác nhận địa chỉ email",
        code_hint="Hoặc dán mã này vào ứng dụng:",
        footer="Nếu bạn không tạo tài khoản, hãy bỏ qua email này.",
    ),
}

_RESET: dict[Locale, _Copy] = {
    "en": _Copy(
        subject="Reset your password",
        greeting="Hi,",
        intro=("Someone asked to reset the password of your account.",),
        action_label="Reset your password",
        code_hint="Or paste this code in the app:",
        footer="The link works once. If this was not you, you can ignore this email.",
    ),
    "vi": _Copy(
        subject="Đặt lại mật khẩu của bạn",
        greeting="Chào bạn,",
        intro=("Ai đó đã yêu cầu đặt lại mật khẩu cho tài khoản của bạn.",),
        action_label="Đặt lại mật khẩu",
        code_hint="Hoặc dán mã này vào ứng dụng:",
        footer="Liên kết chỉ dùng được một lần. Nếu không phải bạn, hãy bỏ qua email này.",
    ),
}


def _render(copy: _Copy, locale: Locale, link: str, token: str) -> RenderedEmail:
    return render_email(
        EmailContent(
            locale=locale,
            subject=copy.subject,
            greeting=copy.greeting,
            intro=copy.intro,
            action_label=copy.action_label,
            action_url=link,
            code_hint=copy.code_hint,
            code=token,
            footer=copy.footer,
        )
    )


def verification_email(token: str, locale: Locale, url: str) -> RenderedEmail:
    return _render(_VERIFY[locale], locale, url.format(token=token), token)


def reset_password_email(token: str, locale: Locale, url: str) -> RenderedEmail:
    return _render(_RESET[locale], locale, url.format(token=token), token)
