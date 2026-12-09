"""FastAPI application. Interactive documentation is served at /docs."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from safeshift import __version__
from safeshift.api import routes_account, routes_assistant, routes_public
from safeshift.config import get_settings

DESCRIPTION = """
Heat-stress (WBGT) and dust forecasts for outdoor work in Qatar.

Every hour is classed **safe**, **caution** or **stop** using Qatar's Ministerial
Decision No. 17 of 2021 (summer midday ban; stop above 32.1 °C WBGT) plus a 30.1-32.1 °C
caution band. Forecasts are planning estimates, not legal on-site measurements.

Public: map, forecast and history. Signed in (Bearer token from `/auth/login`): saved sites.
"""


def create_app() -> FastAPI:
    app = FastAPI(title="SafeShift Qatar API", version=__version__, description=DESCRIPTION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(routes_public.router)
    app.include_router(routes_account.router)
    app.include_router(routes_assistant.router)
    return app


app = create_app()
