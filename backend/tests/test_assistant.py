"""Assistant tests. Gemini is mocked; forecasts are hand-written test inputs, not real weather."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from safeshift.api.deps import get_engine
from safeshift.api.main import create_app
from safeshift.assistant.chat import URL, AssistantError, RateLimiter, _conversation, ask
from safeshift.assistant.tools import (
    ToolError,
    find_place,
    get_accuracy,
    get_rules,
    get_site_forecast,
)
from safeshift.config import Settings, get_settings
from safeshift.ingest.grid_setup import setup

NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)


@pytest.fixture
def db(clean_data: Engine) -> Engine:
    setup(clean_data)
    start = NOW + timedelta(hours=1)
    with clean_data.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO weather_forecast (point_id, ts, issued_at, wbgt) "
                "SELECT g.id, :ts, :issued, :w FROM grid_point g WHERE g.grid = 'wx_0.10'"
            ),
            [
                {"ts": start + timedelta(hours=i), "issued": NOW, "w": w}
                for i, w in enumerate([25.0, 31.0, 33.0])
            ],
        )
    return clean_data


def gemini(*responses: dict) -> respx.Route:
    return respx.post(URL).mock(side_effect=[httpx.Response(200, json=r) for r in responses])


def call(name: str, args: dict, cid: str = "c1") -> dict:
    return {
        "steps": [
            {"type": "thought", "signature": "sig"},
            {"type": "function_call", "name": name, "arguments": args, "id": cid},
        ]
    }


def reply(t: str) -> dict:
    return {"steps": [{"type": "text", "text": t}]}


# ----------------------------------------------------------------------------- places


@pytest.mark.parametrize(
    ("query", "name"),
    [
        ("Lusail", "Lusail"),
        ("لوسيل", "Lusail"),
        ("الوكرة", "Al Wakrah"),
        ("wakra", "Al Wakrah"),
        ("al-khor", "Al Khor"),
        ("رأس لفان", "Ras Laffan"),
        ("راس لفان", "Ras Laffan"),
        ("Lusail marina", "Lusail"),
        ("education city", "Al Rayyan"),
    ],
)
def test_finds_places_in_english_and_arabic(query: str, name: str) -> None:
    p = find_place(query)
    assert p is not None and p.name == name


def test_unknown_place() -> None:
    assert find_place("Riyadh") is None
    with pytest.raises(ToolError, match="Known places"):
        get_site_forecast(None, {"place": "Riyadh"}, NOW)  # type: ignore[arg-type]


# ----------------------------------------------------------------------------- tools


def test_site_forecast_tool(db: Engine) -> None:
    out = get_site_forecast(db, {"place": "لوسيل"}, NOW)
    assert out["place"] == "Lusail"
    assert [h["status"] for h in out["hours"]][:3] in (["safe", "caution", "stop"], ["stop"] * 3)
    assert out["times_are"].startswith("Qatar time")


def test_windows_ending_at_midnight_read_24_00() -> None:
    from safeshift.assistant.tools import _until
    from safeshift.rules import QATAR_TZ

    assert _until(datetime(2026, 12, 10, 0, 0, tzinfo=QATAR_TZ)) == "2026-12-09 24:00"
    assert _until(datetime(2026, 12, 10, 15, 0, tzinfo=QATAR_TZ)) == "2026-12-10 15:00"


def test_rules_and_accuracy_tools(db: Engine) -> None:
    rules = " ".join(get_rules(db, {}, NOW)["rules"])
    assert "32.1" in rules and "10:00-15:30" in rules
    with pytest.raises(ToolError, match="not run yet"):
        get_accuracy(db, {}, NOW)


# ----------------------------------------------------------------------------- loop


@respx.mock
def test_answers_from_a_tool_result(db: Engine) -> None:
    route = gemini(
        call("get_site_forecast", {"place": "لوسيل"}), reply("Lusail: stop at the third hour.")
    )
    a = ask(
        db,
        [{"role": "user", "content": "متى أتوقف عن العمل في لوسيل؟"}],
        api_key="k",
        model="m",
        thinking_level="minimal",
    )
    assert a.text == "Lusail: stop at the third hour."
    assert a.sources == ["Site forecast"]
    first, second = (json.loads(c.request.content) for c in route.calls)
    assert route.calls[0].request.headers["x-goog-api-key"] == "k"
    assert first["store"] is False and first["model"] == "m"
    assert first["generation_config"] == {"temperature": 0.2, "thinking_level": "minimal"}
    assert "لوسيل" in first["input"][0]["content"]
    steps = second["input"]
    assert steps[1] == {"type": "thought", "signature": "sig"}  # model steps passed back as-is
    result = steps[-1]
    assert result["type"] == "function_result" and result["call_id"] == "c1"
    assert json.loads(result["result"][0]["text"])["place"] == "Lusail"


@respx.mock
def test_tool_errors_go_back_to_the_model(db: Engine) -> None:
    route = gemini(call("get_site_forecast", {"place": "Riyadh"}), reply("I only cover Qatar."))
    a = ask(db, [{"role": "user", "content": "Riyadh?"}], api_key="k", model="m")
    assert a.text == "I only cover Qatar." and a.sources == []
    result = json.loads(route.calls[1].request.content)["input"][-1]
    assert "Unknown place" in json.loads(result["result"][0]["text"])["error"]


@respx.mock
def test_reads_output_text_when_given(db: Engine) -> None:
    gemini(
        {
            "steps": [{"type": "model_output", "content": [{"type": "text", "text": "ignored"}]}],
            "output_text": "Hello",
        }
    )
    assert ask(db, [{"role": "user", "content": "hi"}], api_key="k", model="m").text == "Hello"


@respx.mock
def test_quota_errors_become_a_clear_message(db: Engine) -> None:
    respx.post(URL).mock(return_value=httpx.Response(429, json={}))
    with pytest.raises(AssistantError, match="busy") as e:
        ask(db, [{"role": "user", "content": "hi"}], api_key="k", model="m")
    assert e.value.status == 503


@respx.mock
def test_stops_after_too_many_rounds(db: Engine) -> None:
    respx.post(URL).mock(side_effect=lambda _req: httpx.Response(200, json=call("get_rules", {})))
    with pytest.raises(AssistantError, match="too many steps"):
        ask(db, [{"role": "user", "content": "rules"}], api_key="k", model="m")


def test_earlier_turns_are_passed_as_text() -> None:
    msgs = [
        {"role": "user", "content": "Lusail tomorrow?"},
        {"role": "assistant", "content": "Safe all day."},
        {"role": "user", "content": "And Dukhan?"},
    ]
    s = _conversation(msgs)
    assert "User: Lusail tomorrow?\nAssistant: Safe all day." in s
    assert s.endswith("And Dukhan?\n\n(Reply in English.)")


def test_reply_language_follows_the_latest_message() -> None:
    from safeshift.assistant.chat import reply_language

    assert reply_language("ما هي ساعات العمل الآمنة في الوكرة؟") == "Arabic"
    assert reply_language("Is Lusail safe at 13:00?") == "English"
    assert reply_language("هل Lusail آمنة؟") == "Arabic"  # mostly Arabic
    after_arabic = [
        {"role": "user", "content": "متى يبدأ الحظر؟"},
        {"role": "assistant", "content": "من 1 يونيو."},
        {"role": "user", "content": "Who will win the World Cup?"},
    ]
    assert _conversation(after_arabic).endswith("(Reply in English.)")


def test_rate_limiter() -> None:
    r = RateLimiter(per_minute=2, per_day=3)
    r.check("a", now=0)
    r.check("a", now=1)
    with pytest.raises(AssistantError, match="Wait a minute"):
        r.check("a", now=2)
    r.check("a", now=70)  # a minute later
    with pytest.raises(AssistantError, match="today's limit"):
        r.check("b", now=71)


# ----------------------------------------------------------------------------- endpoint


@pytest.fixture
def client(db: Engine) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://unused",
        gemini_api_key="k",
        assistant_per_minute=2,
        assistant_per_day=100,
    )
    with TestClient(app) as c:
        yield c


@respx.mock
def test_endpoint(client: TestClient) -> None:
    respx.post(URL).mock(return_value=httpx.Response(200, json=reply("Safe now.")))

    def ask_() -> httpx.Response:
        return client.post(
            "/assistant", json={"messages": [{"role": "user", "content": "Doha now?"}]}
        )

    r = ask_()
    assert r.status_code == 200 and r.json() == {"answer": "Safe now.", "sources": []}
    ask_()
    assert ask_().status_code == 429  # third in a minute


def test_endpoint_validation_and_missing_key(db: Engine) -> None:
    app = create_app()
    app.dependency_overrides[get_engine] = lambda: db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql://unused", gemini_api_key=None
    )
    with TestClient(app) as c:
        msg = {"messages": [{"role": "user", "content": "hi"}]}
        assert c.post("/assistant", json=msg).status_code == 503
        last_is_assistant = {"messages": [{"role": "assistant", "content": "hi"}]}
        assert c.post("/assistant", json=last_is_assistant).status_code == 422
        assert (
            c.post(
                "/assistant", json={"messages": [{"role": "user", "content": "x" * 1001}]}
            ).status_code
            == 422
        )


def test_instructions_route_rule_questions_to_get_rules() -> None:
    from safeshift.assistant.chat import SYSTEM

    assert "midday ban (its dates and hours), the WBGT limits" in SYSTEM
    assert "get_rules" in SYSTEM.split("Rules for every answer")[0]
