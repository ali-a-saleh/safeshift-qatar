"""Accounts (register, login, me) and saved work sites. Sites need a signed-in user."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from safeshift.api import schemas, services
from safeshift.api.deps import CurrentUser, EngineDep, SettingsDep
from safeshift.api.security import (
    DUMMY_HASH,
    AuthNotConfiguredError,
    create_access_token,
    hash_password,
    verify_password,
)

router = APIRouter()


# ----------------------------------------------------------------------------- auth


@router.post(
    "/auth/register",
    response_model=schemas.UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["auth"],
)
def register(body: schemas.RegisterIn, engine: EngineDep) -> schemas.UserOut:
    email = body.email.lower()
    try:
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    "INSERT INTO app_user (email, password_hash) VALUES (:e, :h) "
                    "RETURNING id, email"
                ),
                {"e": email, "h": hash_password(body.password)},
            ).one()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, "email already registered") from exc
    return schemas.UserOut(id=row.id, email=row.email)


@router.post("/auth/login", response_model=schemas.TokenOut, tags=["auth"])
def login(body: schemas.LoginIn, engine: EngineDep, settings: SettingsDep) -> schemas.TokenOut:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, password_hash FROM app_user WHERE email = :e"),
            {"e": body.email.lower()},
        ).one_or_none()
    # Same work and same message whether the email exists or not.
    ok = verify_password(row.password_hash if row else DUMMY_HASH, body.password)
    if row is None or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong email or password")
    try:
        token, expires_in = create_access_token(row.id, settings)
    except AuthNotConfiguredError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    return schemas.TokenOut(access_token=token, expires_in=expires_in)


@router.get("/auth/me", response_model=schemas.UserOut, tags=["auth"])
def me(user: CurrentUser) -> schemas.UserOut:
    return schemas.UserOut(id=user.id, email=user.email)


# ----------------------------------------------------------------------------- sites

_SITE_COLUMNS = "id, name, lat, lon, created_at"


def _site_or_404(engine: EngineDep, user_id: int, site_id: int) -> schemas.SiteOut:
    # Filtering by user_id means another user's site looks exactly like a missing one,
    # so the API never confirms that someone else's site id exists.
    with engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {_SITE_COLUMNS} FROM site WHERE id = :id AND user_id = :u"),
            {"id": site_id, "u": user_id},
        ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "site not found")
    return schemas.SiteOut(**row._mapping)


@router.get("/sites", response_model=list[schemas.SiteOut], tags=["sites"])
def list_sites(user: CurrentUser, engine: EngineDep) -> list[schemas.SiteOut]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {_SITE_COLUMNS} FROM site WHERE user_id = :u ORDER BY id"),
            {"u": user.id},
        ).all()
    return [schemas.SiteOut(**r._mapping) for r in rows]


@router.post(
    "/sites", response_model=schemas.SiteOut, status_code=status.HTTP_201_CREATED, tags=["sites"]
)
def create_site(
    body: schemas.SiteIn, user: CurrentUser, engine: EngineDep, settings: SettingsDep
) -> schemas.SiteOut:
    try:
        services.nearest_grid_point(engine, body.lat, body.lon)  # must be inside Qatar
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    try:
        with engine.begin() as conn:
            count = conn.execute(
                text("SELECT count(*) FROM site WHERE user_id = :u"), {"u": user.id}
            ).scalar_one()
            if count >= settings.max_sites_per_user:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, f"limit of {settings.max_sites_per_user} sites"
                )
            row = conn.execute(
                text(
                    f"""
                    INSERT INTO site (user_id, name, lat, lon, geom)
                    VALUES (:u, :n, :lat, :lon, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))
                    RETURNING {_SITE_COLUMNS}
                    """
                ),
                {"u": user.id, "n": body.name, "lat": body.lat, "lon": body.lon},
            ).one()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "you already have a site with that name"
        ) from exc
    return schemas.SiteOut(**row._mapping)


@router.get("/sites/{site_id}", response_model=schemas.SiteOut, tags=["sites"])
def get_site(site_id: int, user: CurrentUser, engine: EngineDep) -> schemas.SiteOut:
    return _site_or_404(engine, user.id, site_id)


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["sites"])
def delete_site(site_id: int, user: CurrentUser, engine: EngineDep) -> Response:
    with engine.begin() as conn:
        deleted = conn.execute(
            text("DELETE FROM site WHERE id = :id AND user_id = :u"),
            {"id": site_id, "u": user.id},
        ).rowcount
    if not deleted:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "site not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sites/{site_id}/forecast", response_model=schemas.ForecastOut, tags=["sites"])
def site_forecast(site_id: int, user: CurrentUser, engine: EngineDep) -> schemas.ForecastOut:
    site = _site_or_404(engine, user.id, site_id)
    return services.forecast_for(engine, site.lat, site.lon)
