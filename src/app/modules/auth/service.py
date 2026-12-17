import uuid
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Final, cast

from redis.asyncio import Redis

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError, ForbiddenError, UnauthorizedError
from app.core.mail import RenderedEmail
from app.core.security import (
    OneShotTokenType,
    TokenClaims,
    TokenEncoder,
    hash_password,
    verify_password_async,
)
from app.modules.auth.schemas import LoginRequest, TokenPair
from app.modules.auth.templates import reset_password_email, verification_email
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate
from app.modules.users.service import UserService
from app.modules.users.tasks import send_email
from app.shared.locale import Locale
from app.shared.schemas import ErrorCode

_RT_PREFIX: Final = "auth:rt:"
_FAMILY_PREFIX: Final = "auth:fam:"
_USED_PREFIX: Final = "auth:used:"
_USER_FAMILIES_PREFIX: Final = "auth:user:"
_FAMILIES_SUFFIX: Final = ":families"
_REVOKED: Final = "revoked"
_CONSUMED: Final = 1
_UNKNOWN_USER_HASH: Final = hash_password("no account has this password")

# Consume a refresh token and detect reuse in one round trip. Redis serialises scripts, so
# exactly one of two concurrent refreshes wins; the loser sees a missing token and kills the
# family. A token that is gone is indistinguishable from theft, so it is treated as theft.
_CONSUME_SCRIPT: Final = """
local revoked = redis.call('GET', KEYS[2])
if revoked then return -1 end
if redis.call('DEL', KEYS[1]) == 0 then
  redis.call('SET', KEYS[2], ARGV[2], 'EX', ARGV[1])
  return 0
end
redis.call('SET', KEYS[3], '1', 'EX', ARGV[1])
return 1
"""


class AuthService:
    def __init__(
        self,
        users: UserService,
        tokens: TokenEncoder,
        redis: Redis,
        settings: Settings,
    ) -> None:
        self.users = users
        self.tokens = tokens
        self.redis = redis
        self.settings = settings

    async def _issue(self, user: User, *, family: str | None = None) -> TokenPair:
        """Mint a token pair and register its refresh token as the head of a family."""
        lineage = family or uuid.uuid4().hex
        # A refresh comes every access-token lifetime while someone works: close enough to
        # "last active" without a write per request.
        await self.users.mark_seen(user)
        ttl = self.tokens.refresh_ttl
        access, expires_in = self.tokens.encode(
            str(user.id), "access", version=user.token_version, family=lineage
        )
        refresh, _, jti = self.tokens.encode_refresh(
            str(user.id), lineage, version=user.token_version
        )
        families_key = self._families_key(user.id)
        pipe = self.redis.pipeline()
        pipe.set(_RT_PREFIX + jti, lineage, ex=ttl)
        pipe.sadd(families_key, lineage)
        pipe.expire(families_key, ttl)
        await pipe.execute()
        return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)

    async def register(self, data: UserCreate, locale: Locale = "en") -> TokenPair:
        if not self.settings.self_registration_enabled:
            raise ForbiddenError("Self-registration is disabled")
        user = await self.users.create(data, locale)
        await self._send_verification(user, locale)
        return await self._issue(user)

    async def login(self, data: LoginRequest) -> TokenPair:
        user = await self.users.get_by_email(data.email)
        # An unknown email still pays for a hash, so timing does not tell which accounts exist.
        hashed = user.hashed_password if user is not None else _UNKNOWN_USER_HASH
        if not await verify_password_async(data.password, hashed) or user is None:
            raise UnauthorizedError("Invalid email or password", code=ErrorCode.INVALID_CREDENTIALS)
        if not user.is_active:
            raise UnauthorizedError("Account is disabled", code=ErrorCode.ACCOUNT_DISABLED)
        return await self._issue(user)

    async def refresh(self, refresh_token: str) -> TokenPair:
        claims = self.tokens.decode(refresh_token, "refresh")
        family = claims.fam if claims else None
        if claims is None or family is None:
            raise UnauthorizedError("Invalid refresh token", code=ErrorCode.INVALID_TOKEN)
        user = await self.users.get(claims.sub)
        if user is None or not user.is_active or claims.ver != user.token_version:
            raise UnauthorizedError("Invalid refresh token", code=ErrorCode.INVALID_TOKEN)
        if await self._consume(claims.jti, family) != _CONSUMED:
            raise UnauthorizedError("Invalid refresh token", code=ErrorCode.INVALID_TOKEN)
        return await self._issue(user, family=family)

    async def logout(self, refresh_token: str, *, all_devices: bool = False) -> None:
        claims = self.tokens.decode(refresh_token, "refresh")
        family = claims.fam if claims else None
        if claims is None or family is None:
            return
        if all_devices:
            await self._revoke_user_families(claims.sub)
            return
        await self._revoke_family(family)
        await self.redis.delete(_RT_PREFIX + claims.jti)

    async def authenticate(self, access_token: str) -> User:
        claims = self.tokens.decode(access_token, "access")
        if claims is None:
            raise UnauthorizedError("Invalid or expired token", code=ErrorCode.INVALID_TOKEN)
        user = await self.users.get(claims.sub)
        if user is None or not user.is_active or claims.ver != user.token_version:
            raise UnauthorizedError("Invalid or expired token", code=ErrorCode.INVALID_TOKEN)
        return user

    async def verify_email(self, token: str) -> None:
        claims = self._one_shot(token, "email_verify")
        await self._consume_one_shot(claims)
        user = await self._load(claims)
        if user.email_verified:
            raise ConflictError("Email already verified", code=ErrorCode.EMAIL_ALREADY_VERIFIED)
        await self.users.mark_verified(user)

    async def resend_verification(self, email: str, locale: Locale) -> None:
        """Silent for unknown or already verified addresses, so it cannot enumerate accounts."""
        user = await self.users.get_by_email(email)
        if user is None or user.email_verified:
            return
        await self._send_verification(user, locale)

    async def forgot_password(self, email: str, locale: Locale) -> None:
        """Silent for unknown addresses: the response is the same either way."""
        user = await self.users.get_by_email(email)
        if user is None:
            return
        token, _, _ = self.tokens.encode_one_shot(
            str(user.id), "password_reset", version=user.token_version
        )
        self._send(
            user.email, reset_password_email(token, locale, self.settings.reset_password_url)
        )

    async def reset_password(self, token: str, password: str) -> None:
        claims = self._one_shot(token, "password_reset")
        await self._consume_one_shot(claims)
        user = await self._load(claims)
        await self.users.set_password(user, password)
        await self._revoke_user_families(user.id)

    async def change_password(self, user: User, current_password: str, new_password: str) -> None:
        if not await verify_password_async(current_password, user.hashed_password):
            raise AppError(
                "Password is incorrect", code=ErrorCode.WRONG_PASSWORD, field="currentPassword"
            )
        await self.users.set_password(user, new_password)
        await self._revoke_user_families(user.id)

    def _one_shot(self, token: str, token_type: OneShotTokenType) -> TokenClaims:
        claims = self.tokens.decode(token, token_type)
        if claims is None:
            raise UnauthorizedError("Invalid or expired token", code=ErrorCode.INVALID_TOKEN)
        return claims

    async def _load(self, claims: TokenClaims) -> User:
        user = await self.users.get(claims.sub)
        if user is None or not user.is_active or claims.ver != user.token_version:
            raise UnauthorizedError("Invalid or expired token", code=ErrorCode.INVALID_TOKEN)
        return user

    async def _consume_one_shot(self, claims: TokenClaims) -> None:
        """Mark a single-use token spent; the second use is indistinguishable from a forged one."""
        remaining = max(1, int(claims.exp - datetime.now(UTC).timestamp()))
        is_fresh = bool(await self.redis.set(_USED_PREFIX + claims.jti, "1", nx=True, ex=remaining))
        if not is_fresh:
            raise UnauthorizedError("Token already used", code=ErrorCode.INVALID_TOKEN)

    async def _send_verification(self, user: User, locale: Locale) -> None:
        token, _, _ = self.tokens.encode_one_shot(
            str(user.id), "email_verify", version=user.token_version
        )
        self._send(user.email, verification_email(token, locale, self.settings.verify_email_url))

    @staticmethod
    def _send(to: str, template: RenderedEmail) -> None:
        """Hand the email to the worker: a slow or failing SMTP server must not fail the request."""

        send_email.delay(to, template.subject, template.text, template.html)

    async def _consume(self, jti: str, family: str) -> int:
        result = await cast(
            Awaitable[str],
            self.redis.eval(
                _CONSUME_SCRIPT,
                3,
                _RT_PREFIX + jti,
                _FAMILY_PREFIX + family,
                _USED_PREFIX + jti,
                str(self.tokens.refresh_ttl),
                _REVOKED,
            ),
        )
        return int(result)

    async def _revoke_family(self, family: str) -> None:
        await self.redis.set(_FAMILY_PREFIX + family, _REVOKED, ex=self.tokens.refresh_ttl)

    async def _revoke_user_families(self, user_id: uuid.UUID) -> None:
        key = self._families_key(user_id)
        members = await cast(Awaitable[set[bytes | str]], self.redis.smembers(key))  # pyright: ignore[reportUnknownMemberType] -- redis-py stubs; the members are family ids
        families = {family.decode() if isinstance(family, bytes) else family for family in members}
        if families:
            ttl = self.tokens.refresh_ttl
            pipe = self.redis.pipeline()
            for family in families:
                pipe.set(_FAMILY_PREFIX + family, _REVOKED, ex=ttl)
            await pipe.execute()
        await self.redis.delete(key)

    @staticmethod
    def _families_key(user_id: uuid.UUID) -> str:
        return f"{_USER_FAMILIES_PREFIX}{user_id}{_FAMILIES_SUFFIX}"
