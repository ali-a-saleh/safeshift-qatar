"""Secret calendar-feed code for each saved site.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 64 hex characters (256 random bits) from two built-in random UUIDs.
RANDOM_TOKEN = (
    "replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '')"
)


def upgrade() -> None:
    op.execute(f"ALTER TABLE site ADD COLUMN calendar_token text NOT NULL DEFAULT {RANDOM_TOKEN}")
    op.execute("CREATE UNIQUE INDEX site_calendar_token_idx ON site (calendar_token)")


def downgrade() -> None:
    op.execute("DROP INDEX site_calendar_token_idx")
    op.execute("ALTER TABLE site DROP COLUMN calendar_token")
