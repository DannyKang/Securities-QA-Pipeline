"""Chat API for Unit 3: POST /v1/chat with SSE streaming."""

import json
import logging
import re

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.core.orchestrator import Orchestrator

logger = logging.getLogger("graphrag.api.chat")

router = APIRouter()


class ChatRequest(BaseModel):
    messages: list[dict]  # [{"role": "user", "content": "..."}]
    persona: str = "analyst"   # Unit 6 추가
    rag_mode: str = "graphrag"


def _get_orchestrator(request: Request) -> Orchestrator:
    """Get orchestrator from app state (constructed during lifespan)."""
    return request.app.state.orchestrator


def _format_sse(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


_CITE_RE = re.compile(r"<<CITE:[^>]*>>")


class _CiteStripper:
    """Minimal safety-net: strip any <<CITE:...>> tags that slip through.

    The streaming prompt (STREAM_PROMPT_TEMPLATE) does not ask the LLM
    to produce CITE tags or citation JSON, so this is just a fallback.
    """

    def feed(self, chunk: str) -> str:
        return _CITE_RE.sub("", chunk)

    def flush(self) -> str:
        return ""


async def _generate_sse(query: str, persona: str, orchestrator: Orchestrator):
    """SSE generator — streams pipeline events + answer tokens in real-time."""
    stripper = _CiteStripper()

    async for event_type, data in orchestrator.run_stream(query, persona=persona):
        if event_type == "stage":
            payload: dict = {
                "type": "stage",
                "stage": data.stage,
                "status": data.status,
                "ms": data.ms,
            }
            if data.detail:
                payload["detail"] = data.detail
            yield _format_sse(payload)

        elif event_type == "agent":
            yield _format_sse({"type": "agent", "agent": data, "status": "start"})
            yield _format_sse({"type": "agent", "agent": data, "status": "done", "ms": 0})

        elif event_type == "answer_chunk":
            cleaned = stripper.feed(data)
            if cleaned:
                yield _format_sse({"type": "answer", "content": cleaned})

        elif event_type == "done":
            # Flush any remaining buffered text
            tail = stripper.flush()
            if tail:
                yield _format_sse({"type": "answer", "content": tail})
            yield _format_sse({"type": "done", **data})


@router.post("/v1/chat")
async def chat(
    request: ChatRequest,
    orchestrator: Orchestrator = Depends(_get_orchestrator),
):
    # 마지막 user 메시지 추출
    query = ""
    for msg in reversed(request.messages):
        if msg.get("role") == "user":
            query = msg.get("content", "")
            break

    return StreamingResponse(
        _generate_sse(query, request.persona, orchestrator),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
