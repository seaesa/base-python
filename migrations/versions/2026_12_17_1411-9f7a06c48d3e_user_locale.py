"""Store each user's language so the API writes their emails in it.

Revision ID: 9f7a06c48d3e
Revises: fce28ed46911
Create Date: 2026-12-17 14:11:23.323711

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9f7a06c48d3e"
down_revision: str | Sequence[str] | None = "fce28ed46911"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A constant default: Postgres adds the column without rewriting the table.
    op.add_column(
        "users", sa.Column("locale", sa.String(length=8), server_default="en", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("users", "locale")
