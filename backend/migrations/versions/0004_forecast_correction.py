"""Station-calibrated forecast correction: corrected WBGT and a record of each training run.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # WBGT recomputed from corrected temperature and dewpoint. NULL when no correction is
    # in use. The API uses the higher of wbgt and wbgt_corrected for decisions.
    op.execute("ALTER TABLE weather_forecast ADD COLUMN wbgt_corrected real")
    op.execute(
        """
        CREATE TABLE model_run (
            id          bigserial PRIMARY KEY,
            created_at  timestamptz NOT NULL DEFAULT now(),
            deployed    boolean NOT NULL,
            reason      text NOT NULL,
            report      jsonb NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE model_run")
    op.execute("ALTER TABLE weather_forecast DROP COLUMN wbgt_corrected")
