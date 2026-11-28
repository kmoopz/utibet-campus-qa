"""Chat endpoints: SSE streaming and one-shot JSON."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ..config import Settings
from ..schemas import ChatRequest, ChatResponse
from .deps import get_agent, get_settings

router = APIRouter(prefix="/api", tags=["chat"])


def _validate(payload: ChatRequest, settings: Settings) -> ChatRequest:
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="message must not be blank")
    if len(message) > settings.max_message_chars:
        raise HTTPException(
            status_code=413,
            detail=f"message is longer than {settings.max_message_chars} characters",
        )
    return payload.model_copy(update={"message": message})


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat", response_model=ChatResponse, summary="One-shot chat with structured result")
def chat(
    payload: ChatRequest,
    agent=Depends(get_agent),
    settings: Settings = Depends(get_settings),
) -> ChatResponse:
    payload = _validate(payload, settings)
    try:
        result = agent.chat_once(payload)
    except Exception as exc:  # pragma: no cover - provider failures
        raise HTTPException(status_code=502, detail=f"chat failed: {exc}") from exc
    return ChatResponse(**result)


@router.post("/chat/stream", summary="Streaming chat (text/event-stream)")
def chat_stream(
    payload: ChatRequest,
    agent=Depends(get_agent),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    payload = _validate(payload, settings)

    def event_stream():
        try:
            for event, data in agent.stream_turn(payload):
                yield _sse(event, data)
        except Exception as exc:  # pragma: no cover - defensive transport guard
            yield _sse("error", {"code": "STREAM_FAILED", "message": str(exc)[:500]})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
