"""Numbered-page query parameters shared by every list endpoint."""

from pydantic import Field

from app.shared.schemas import Schema


class PageParams(Schema):
    """Numbered pages for tables a person browses."""

    page: int = Field(default=1, ge=1, le=10_000)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size
