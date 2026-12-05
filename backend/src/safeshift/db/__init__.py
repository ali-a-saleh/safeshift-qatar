"""Database access: engine, migrations and table definitions."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine

from safeshift.config import get_settings

_SOURCE_DIR = Path(__file__).resolve().parents[3]
# Editable installs find the backend folder from the source tree; installed copies
# (e.g. the Docker image) use the working directory, which holds migrations/ and data/.
BACKEND_DIR = _SOURCE_DIR if (_SOURCE_DIR / "alembic.ini").exists() else Path.cwd()


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_settings().database_url, pool_pre_ping=True)


def migrate(url: str | None = None) -> None:
    """Apply all Alembic migrations to the given database."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or get_settings().database_url)
    command.upgrade(cfg, "head")
