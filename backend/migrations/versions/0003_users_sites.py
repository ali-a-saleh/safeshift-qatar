"""Users and their saved work sites.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE app_user (
            id              bigserial PRIMARY KEY,
            email           text NOT NULL UNIQUE CHECK (email = lower(email)),
            password_hash   text NOT NULL,
            created_at      timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE site (
            id              bigserial PRIMARY KEY,
            user_id         bigint NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
            name            text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
            lat             double precision NOT NULL,
            lon             double precision NOT NULL,
            geom            geometry(Point, 4326) NOT NULL,
            created_at      timestamptz NOT NULL DEFAULT now(),
            UNIQUE (user_id, name)
        )
        """
    )
    op.execute("CREATE INDEX site_user_idx ON site (user_id)")


def downgrade() -> None:
    op.execute("DROP TABLE site")
    op.execute("DROP TABLE app_user")
