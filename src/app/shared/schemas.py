from datetime import datetime
from enum import StrEnum
from typing import Annotated, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, JsonValue, field_validator
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

type ErrorParam = str | int | float | bool
type JsonDict = dict[str, JsonValue]
T = TypeVar("T")


class Schema(BaseModel):
    """Base for every API schema: snake_case in Python, camelCase on the wire."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

    @field_validator("*", mode="before")
    @classmethod
    def _refuse_nul(cls, value: object) -> object:
        # Postgres text cannot hold U+0000; refuse it here instead of failing in the database.
        if isinstance(value, str) and "\x00" in value:
            raise PydanticCustomError("nul_not_allowed", "Text cannot contain U+0000")
        return value


def _refuse_none(value: object) -> object:
    if value is None:
        raise PydanticCustomError("null_not_allowed", "This field cannot be null")
    return value


def _drop_null(schema: JsonDict) -> None:
    schema.pop("default", None)  # `null` is not a value the client may send
    options = schema.pop("anyOf", [])
    if not isinstance(options, list):
        return
    kept = [option for option in options if option != {"type": "null"}]
    first = kept[0] if len(kept) == 1 else None
    if isinstance(first, dict):
        schema.update(first)


# Plain aliases (not `type X = ...`), so OpenAPI inlines them instead of naming a schema.
NotNull = Annotated[T | None, BeforeValidator(_refuse_none), Field(json_schema_extra=_drop_null)]
"""A PATCH field that may be omitted but not sent as `null` (its column is NOT NULL).

Validators skip omitted fields, so `PATCH {"status": "done"}` works while
`PATCH {"title": null}` is a 422; the OpenAPI schema says the same (no `null`).
"""


def _iso_only(value: object) -> object:
    if isinstance(value, int | float):
        raise PydanticCustomError("datetime_type", "Send an RFC 3339 date-time string")
    return value


IsoDatetime = Annotated[datetime, BeforeValidator(_iso_only)]
"""A date-time from the client: an RFC 3339 string only, never a bare number."""


class ErrorCode(StrEnum):
    """Every error code the API can return. Exported to OpenAPI as an enum, so the
    client gets a typed union and translates each one.
    Add a member here before raising a new code."""

    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    INVALID_CREDENTIALS = "invalid_credentials"
    WRONG_PASSWORD = "wrong_password"  # noqa: S105 -- an error code, not a secret
    INVALID_TOKEN = "invalid_token"  # noqa: S105 -- an error code, not a secret
    ACCOUNT_DISABLED = "account_disabled"
    EMAIL_NOT_VERIFIED = "email_not_verified"
    EMAIL_ALREADY_VERIFIED = "email_already_verified"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    EMAIL_TAKEN = "email_taken"
    FILE_TOO_LARGE = "file_too_large"
    FILE_TYPE_NOT_ALLOWED = "file_type_not_allowed"
    OWN_ACCESS_REQUIRED = "own_access_required"
    VALIDATION_ERROR = "validation_error"
    RATE_LIMITED = "rate_limited"
    HTTP_ERROR = "http_error"
    INTERNAL_ERROR = "internal_error"


class FieldError(Schema):
    """Error attached to one input field (dot path of camelCase names, e.g. `items.0.title`).

    `code` is an `ErrorCode` for domain errors raised with `field=…`, or a Pydantic error
    type (`missing`, `string_too_short`, …) for request validation; `params` carries
    values for interpolation (e.g. `{"min_length": 8}`).
    """

    field: str
    code: str
    message: str
    params: dict[str, ErrorParam] | None = None


class ErrorResponse(Schema):
    """RFC 9457 problem details (`application/problem+json`) plus `code` and `errors`.

    `type` stays `about:blank`, so `title` is the HTTP status phrase; clients branch on `code`.
    """

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: ErrorCode
    errors: list[FieldError] | None = None
    request_id: str | None = None


class Page[T](Schema):
    """One numbered page and the total row count, for tables with page links."""

    items: list[T]
    total: int
    page: int
    page_size: int
