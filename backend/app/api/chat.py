"""POST /v1/chat – SSE streaming endpoint."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.pipeline.orchestrator import PipelineOrchestrator

logger = logging.getLogger(__name__)

router = APIRouter()


class ChatMessage(BaseModel):
    role: str = "user"
    content: str = ""


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(default_factory=list)
    user_id: str = "anonymous"
    rag_mode: str = "hybrid"


@router.post("/v1/chat")
async def chat(body: ChatRequest, request: Request):
    # Extract last user message as query
    query = ""
    for msg in reversed(body.messages):
        if msg.role == "user" and msg.content.strip():
            query = msg.content.strip()
            break

    if not query:
        return StreamingResponse(
            _single_error("질문을 입력해 주세요."),
            media_type="text/event-stream",
        )

    # Build orchestrator from app state
    state = request.app.state
    orchestrator = PipelineOrchestrator(
        rdb=state.rdb,
        neptune=state.neptune,
        opensearch=state.opensearch,
        bedrock=state.bedrock,
        embedding=state.embedding,
    )

    async def event_stream():
        try:
            async for event in orchestrator.run(query, body.user_id):
                yield f"data: {json.dumps(event.to_dict(), ensure_ascii=False)}\n\n"
        except Exception:
            logger.exception("Pipeline error")
            error_event = {"type": "answer_chunk", "text": "파이프라인 실행 중 오류가 발생했습니다."}
            yield f"data: {json.dumps(error_event, ensure_ascii=False)}\n\n"
            done_event = {"type": "done", "sources": [], "subgraph": {"nodes": [], "edges": []}, "validation": None, "data_sources_used": []}
            yield f"data: {json.dumps(done_event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _single_error(msg: str):
    import json
    yield f"data: {json.dumps({'type': 'answer_chunk', 'text': msg}, ensure_ascii=False)}\n\n"
    yield f"data: {json.dumps({'type': 'done', 'sources': [], 'subgraph': {'nodes': [], 'edges': []}, 'validation': None, 'data_sources_used': []}, ensure_ascii=False)}\n\n"
