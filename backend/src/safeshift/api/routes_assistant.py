"""The assistant endpoint. Answers only from SafeShift's data, in Arabic or English."""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request, status

from safeshift.api import schemas
from safeshift.api.deps import EngineDep, SettingsDep
from safeshift.assistant.chat import AssistantError, RateLimiter, ask
from safeshift.config import Settings

router = APIRouter()


@lru_cache
def _limiter(per_minute: int, per_day: int) -> RateLimiter:
    return RateLimiter(per_minute, per_day)


def limiter(settings: Settings) -> RateLimiter:
    return _limiter(settings.assistant_per_minute, settings.assistant_per_day)


@router.post("/assistant", response_model=schemas.AssistantOut, tags=["assistant"])
def assistant(
    body: schemas.AssistantIn, request: Request, engine: EngineDep, settings: SettingsDep
) -> schemas.AssistantOut:
    """Ask about heat stress at work sites in Qatar. Questions are sent to Google Gemini."""
    if body.messages[-1].role != "user":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "the last message must be the user's"
        )
    if not settings.gemini_api_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "the assistant isn't set up yet")
    try:
        limiter(settings).check(request.client.host if request.client else "unknown")
        answer = ask(
            engine,
            [m.model_dump() for m in body.messages],
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            thinking_level=settings.gemini_thinking_level,
        )
    except AssistantError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return schemas.AssistantOut(answer=answer.text, sources=answer.sources)
