"""Shared FastAPI dependencies: database engine, settings, the signed-in user."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine, text

from safeshift.api.security import AuthNotConfiguredError, decode_access_token
from safeshift.config import Settings, get_settings
from safeshift.db import make_engine


@lru_cache
def _engine() -> Engine:
    return make_engine()


def get_engine() -> Engine:
    """Overridden in tests to point at the test database."""
    return _engine()


EngineDep = Annotated[Engine, Depends(get_engine)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class User:
    id: int
    email: str


def get_current_user(
    engine: EngineDep,
    settings: SettingsDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Not signed in or session expired",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        user_id = decode_access_token(creds.credentials, settings)
    except AuthNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    if user_id is None:
        raise unauthorized
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, email FROM app_user WHERE id = :id"), {"id": user_id}
        ).one_or_none()
    if row is None:  # account deleted after the token was issued
        raise unauthorized
    return User(row.id, row.email)


CurrentUser = Annotated[User, Depends(get_current_user)]
