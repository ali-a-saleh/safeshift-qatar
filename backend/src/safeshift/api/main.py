"""FastAPI entry point. Endpoints for maps, sites and forecasts arrive in week 4."""

from fastapi import FastAPI

from safeshift import __version__

app = FastAPI(
    title="SafeShift Qatar API",
    version=__version__,
    description="Heat-stress (WBGT) and dust forecasts for outdoor work in Qatar.",
)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
