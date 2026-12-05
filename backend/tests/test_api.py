from fastapi.testclient import TestClient

from safeshift import __version__
from safeshift.api.main import app


def test_health() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_hosted_database_urls_use_psycopg() -> None:
    from safeshift.config import Settings

    url = "postgresql://user:pw@example.neon.tech/db?sslmode=require"
    assert Settings(database_url=url).database_url.startswith("postgresql+psycopg://user:pw@")
    assert Settings(database_url="postgres://u@h/d").database_url == "postgresql+psycopg://u@h/d"
