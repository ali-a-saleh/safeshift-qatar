"""API integration tests: real PostGIS database, real HTTP requests through FastAPI.

Forecast and history rows are hand-written test inputs, not real weather.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from safeshift.api.deps import get_engine
from safeshift.api.main import create_app
from safeshift.config import Settings, get_settings
from safeshift.ingest.grid_setup import setup
from safeshift.planning import nearest_grid_point
from safeshift.rules import QATAR_TZ

DOHA = {"lat": 25.2854, "lon": 51.5310}
SECRET = "test-secret-" + "x" * 40


@pytest.fixture(scope="module")
def grid(engine: Engine) -> dict[str, int]:
    return setup(engine)


@pytest.fixture
def client(clean_data: Engine, grid: dict[str, int]) -> Iterator[TestClient]:
    with clean_data.begin() as conn:
        conn.execute(text("TRUNCATE app_user, site RESTART IDENTITY CASCADE"))
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: clean_data
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://unused", jwt_secret=SECRET
    )
    with TestClient(app) as c:
        yield c


def _next_hour() -> datetime:
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)


def store_forecast(engine: Engine, wbgt_for_hour: list[float | None]) -> datetime:
    """Same hourly WBGT series at every grid point, starting next hour. Returns start."""
    start = _next_hour()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM weather_forecast"))
        conn.execute(
            text(
                """
                INSERT INTO weather_forecast (point_id, ts, issued_at, wbgt, temperature_2m,
                                              relative_humidity_2m, wind_speed_10m)
                SELECT g.id, :ts, :issued, :wbgt, 30, 40, 3
                FROM grid_point g WHERE g.grid = 'wx_0.10'
                """
            ),
            [
                {"ts": start + timedelta(hours=i), "issued": start - timedelta(hours=2), "wbgt": w}
                for i, w in enumerate(wbgt_for_hour)
            ],
        )
    return start


def register_and_login(client: TestClient, email: str = "ali@example.com") -> dict[str, str]:
    password = "correct-horse-battery"
    assert (
        client.post("/auth/register", json={"email": email, "password": password}).status_code
        == 201
    )
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ----------------------------------------------------------------------------- public


def test_health_and_ready(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_openapi_docs_list_every_route(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for p in ["/map/wbgt", "/forecast", "/history", "/auth/login", "/sites/{site_id}/forecast"]:
        assert p in paths


def test_forecast_for_doha(client: TestClient, clean_data: Engine) -> None:
    start = store_forecast(clean_data, [25.0, 31.0, 34.0, None])
    r = client.get("/forecast", params=DOHA)
    assert r.status_code == 200
    body = r.json()
    assert body["grid_point"]["distance_km"] < 8
    assert body["stale"] is False
    statuses = [(h["status"], h["reasons"]) for h in body["hours"]]
    # Status of each hour depends on WBGT, plus the midday ban if this runs in summer.
    assert statuses[0][0] in {"safe", "stop"}
    assert "wbgt_near_limit" in statuses[1][1]
    assert statuses[2] == ("stop", [*statuses[2][1][:-1], "wbgt_over_limit"])
    assert "wbgt_missing" in statuses[3][1]
    first = datetime.fromisoformat(body["hours"][0]["time"])
    assert first == start and first.utcoffset() == timedelta(hours=3)  # Qatar time
    assert sum(d["safe_hours"] + d["caution_hours"] + d["stop_hours"] for d in body["days"]) == 4


def test_forecast_outside_qatar_rejected(client: TestClient) -> None:
    assert client.get("/forecast", params={"lat": 40.0, "lon": 51.5}).status_code == 422
    # Inside the bounding box but far from land (Gulf, north-west of the peninsula).
    assert client.get("/forecast", params={"lat": 26.3, "lon": 50.55}).status_code == 422


def test_map_endpoints(client: TestClient, clean_data: Engine, grid: dict[str, int]) -> None:
    start = store_forecast(clean_data, [33.0, 20.0])
    times = client.get("/map/times").json()
    assert [datetime.fromisoformat(t) for t in times["times"]] == [
        start,
        start + timedelta(hours=1),
    ]

    fc = client.get("/map/wbgt").json()  # defaults to the first hour
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == grid["wx_0.10"]
    f = fc["features"][0]
    assert f["geometry"]["type"] == "Point"
    lon, lat = f["geometry"]["coordinates"]
    assert 50 < lon < 52 and 24 < lat < 27  # GeoJSON order is [lon, lat]
    assert {x["properties"]["status"] for x in fc["features"]} == {"stop"}

    later = (start + timedelta(hours=1)).astimezone(QATAR_TZ).isoformat()
    fc2 = client.get("/map/wbgt", params={"time": later}).json()
    assert fc2["features"][0]["properties"]["wbgt"] == 20.0


def test_map_rejects_naive_and_missing_times(client: TestClient, clean_data: Engine) -> None:
    store_forecast(clean_data, [25.0])
    assert client.get("/map/wbgt", params={"time": "2026-07-15T12:00"}).status_code == 422
    assert client.get("/map/wbgt", params={"time": "2020-01-01T12:00+03:00"}).status_code == 404


def test_history_daily_summary(client: TestClient, clean_data: Engine) -> None:
    point = nearest_grid_point(clean_data, DOHA["lat"], DOHA["lon"]).point_id
    day = datetime(2026, 7, 15, tzinfo=QATAR_TZ)
    rows = [
        {"pid": point, "ts": (day + timedelta(hours=h)).astimezone(UTC), "t": 30 + h % 12,
         "w": 34.0 if 11 <= h <= 14 else 28.0}
        for h in range(24)
    ]  # fmt: skip
    with clean_data.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO weather_hourly (dataset, point_id, ts, temperature_2m) "
                "VALUES (1, :pid, :ts, :t)"
            ),
            rows,
        )
        conn.execute(
            text("INSERT INTO wbgt_hourly (dataset, point_id, ts, wbgt) VALUES (1, :pid, :ts, :w)"),
            rows,
        )
    r = client.get("/history", params={**DOHA, "start": "2026-07-15", "end": "2026-07-15"})
    assert r.status_code == 200
    [d] = r.json()["days"]
    assert d == {
        "date": "2026-07-15",
        "max_wbgt": 34.0,
        "max_temperature": 41.0,
        "hours_over_limit": 4,
        "hours_banned": 6,  # 10:00-15:00 hours on a July day
    }
    bad = client.get("/history", params={**DOHA, "start": "2026-07-15", "end": "2026-07-01"})
    assert bad.status_code == 422


# ----------------------------------------------------------------------------- accounts


def test_register_login_me(client: TestClient) -> None:
    headers = register_and_login(client, "Ali@Example.com")
    me = client.get("/auth/me", headers=headers).json()
    assert me["email"] == "ali@example.com"  # stored lower-case


def test_duplicate_email_and_weak_password(client: TestClient) -> None:
    register_and_login(client)
    again = client.post("/auth/register", json={"email": "ali@example.com", "password": "x" * 12})
    assert again.status_code == 409
    short = client.post("/auth/register", json={"email": "b@example.com", "password": "short"})
    assert short.status_code == 422


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient) -> None:
    register_and_login(client)
    wrong = client.post(
        "/auth/login", json={"email": "ali@example.com", "password": "nope-nope-nope"}
    )
    unknown = client.post(
        "/auth/login", json={"email": "who@example.com", "password": "nope-nope-nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_passwords_are_hashed(client: TestClient, clean_data: Engine) -> None:
    register_and_login(client)
    with clean_data.connect() as conn:
        stored = conn.execute(text("SELECT password_hash FROM app_user")).scalar_one()
    assert stored.startswith("$argon2id$")
    assert "correct-horse-battery" not in stored


def test_bad_tokens_rejected(client: TestClient) -> None:
    assert client.get("/sites").status_code == 401
    assert client.get("/sites", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    import jwt

    forged = jwt.encode(
        {"sub": "1", "exp": datetime.now(UTC) + timedelta(hours=1)}, "wrong-key-" * 5
    )
    assert client.get("/sites", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    expired = jwt.encode({"sub": "1", "exp": datetime.now(UTC) - timedelta(seconds=1)}, SECRET)
    assert client.get("/sites", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_login_without_server_secret_is_503(clean_data: Engine, grid: dict[str, int]) -> None:
    with clean_data.begin() as conn:
        conn.execute(text("TRUNCATE app_user, site RESTART IDENTITY CASCADE"))
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: clean_data
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://unused", jwt_secret=None
    )
    with TestClient(app) as c:
        c.post("/auth/register", json={"email": "a@example.com", "password": "long-enough-pw"})
        r = c.post("/auth/login", json={"email": "a@example.com", "password": "long-enough-pw"})
        assert r.status_code == 503


# ----------------------------------------------------------------------------- sites


def test_site_lifecycle(client: TestClient, clean_data: Engine) -> None:
    store_forecast(clean_data, [26.0, 27.0])
    h = register_and_login(client)
    created = client.post("/sites", headers=h, json={"name": " Lusail tower ", **DOHA})
    assert created.status_code == 201
    site = created.json()
    assert site["name"] == "Lusail tower"  # trimmed

    assert [s["id"] for s in client.get("/sites", headers=h).json()] == [site["id"]]
    assert client.get(f"/sites/{site['id']}", headers=h).json()["lat"] == DOHA["lat"]

    fc = client.get(f"/sites/{site['id']}/forecast", headers=h)
    assert fc.status_code == 200 and len(fc.json()["hours"]) == 2

    dup = client.post("/sites", headers=h, json={"name": "Lusail tower", **DOHA})
    assert dup.status_code == 409

    assert client.delete(f"/sites/{site['id']}", headers=h).status_code == 204
    assert client.get(f"/sites/{site['id']}", headers=h).status_code == 404


def test_site_outside_qatar_rejected(client: TestClient) -> None:
    h = register_and_login(client)
    r = client.post("/sites", headers=h, json={"name": "sea", "lat": 26.3, "lon": 50.55})
    assert r.status_code == 422


def test_users_cannot_see_each_others_sites(client: TestClient) -> None:
    alice = register_and_login(client, "alice@example.com")
    bob = register_and_login(client, "bob@example.com")
    site = client.post("/sites", headers=alice, json={"name": "Mesaieed", **DOHA}).json()
    for method, path in [("get", f"/sites/{site['id']}"), ("get", f"/sites/{site['id']}/forecast"),
                         ("delete", f"/sites/{site['id']}")]:  # fmt: skip
        assert getattr(client, method)(path, headers=bob).status_code == 404
    assert client.get("/sites", headers=bob).json() == []
    assert client.get(f"/sites/{site['id']}", headers=alice).status_code == 200


def test_site_limit(client: TestClient) -> None:
    h = register_and_login(client)
    from safeshift.config import Settings as S

    limit = S(database_url="postgresql://unused").max_sites_per_user
    for i in range(limit):
        assert (
            client.post("/sites", headers=h, json={"name": f"site {i}", **DOHA}).status_code == 201
        )
    assert client.post("/sites", headers=h, json={"name": "one more", **DOHA}).status_code == 409


def test_map_series_endpoint(client: TestClient, clean_data: Engine, grid: dict[str, int]) -> None:
    start = store_forecast(clean_data, [33.0, 31.0, None])
    body = client.get("/map/series").json()
    n = grid["wx_0.10"]
    assert len(body["points"]) == n
    assert [datetime.fromisoformat(t) for t in body["times"]] == [
        start + timedelta(hours=i) for i in range(3)
    ]
    assert body["wbgt"][0] == [33.0] * n
    # 2 stop, 1 caution; missing WBGT is caution.
    assert body["status"][1] == [1] * n and body["status"][2] == [1] * n
    assert body["status"][0][0] == 2
    assert len(body["ban"]) == 3


def test_map_series_flags_summer_ban_hours(clean_data: Engine, grid: dict[str, int]) -> None:
    from safeshift.api.services import map_series

    noon = datetime(2026, 7, 15, 9, tzinfo=UTC)  # 12:00 Qatar time
    with clean_data.begin() as conn:
        conn.execute(text("DELETE FROM weather_forecast"))
        conn.execute(
            text(
                "INSERT INTO weather_forecast (point_id, ts, issued_at, wbgt) "
                "SELECT id, :ts, :ts, 25 FROM grid_point WHERE grid = 'wx_0.10'"
            ),
            [{"ts": noon - timedelta(hours=4)}, {"ts": noon}],
        )
    s = map_series(clean_data, now=noon - timedelta(hours=4))
    assert s.ban == [False, True]  # 08:00 is allowed, 12:00 is in the ban
    assert set(s.status[1]) == {2}


def test_correction_can_raise_but_never_lower_the_status(
    client: TestClient, clean_data: Engine
) -> None:
    store_forecast(clean_data, [29.0, 33.0])
    with clean_data.begin() as conn:
        # Hour 1: correction says hotter (31.5 > 29) -> caution. Hour 2: says cooler -> ignored.
        conn.execute(
            text(
                "UPDATE weather_forecast SET wbgt_corrected = CASE WHEN wbgt < 30 THEN 31.5 "
                "ELSE 30.0 END"
            )
        )
    hours = client.get("/forecast", params=DOHA).json()["hours"]
    assert hours[0]["wbgt"] == 31.5 and hours[0]["wbgt_forecast"] == 29.0
    assert "wbgt_near_limit" in hours[0]["reasons"]
    assert hours[1]["wbgt"] == 33.0 and hours[1]["wbgt_corrected"] == 30.0
    assert hours[1]["status"] == "stop"
    series = client.get("/map/series").json()
    assert series["wbgt"][0][0] == 31.5


def test_accuracy_endpoint(client: TestClient, clean_data: Engine) -> None:
    assert client.get("/accuracy").status_code == 404
    with clean_data.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO model_run (deployed, reason, report) "
                "VALUES (false, 'not enough paired data to train and test', '{\"rows\": 0}')"
            )
        )
    body = client.get("/accuracy").json()
    assert body["deployed"] is False and body["report"] == {"rows": 0}
