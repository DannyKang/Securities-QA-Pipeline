"""Behavior 5-1~5-2: Chat API — POST /v1/chat 엔드포인트 + SSE 스트리밍 검증."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.models.agent import AgentResult, AgentType
from app.models.response import OrchestratorResult, StageEvent
from app.models.traversal import Subgraph, SubgraphNode


def _mock_stream_events():
    """Return list of (event_type, data) tuples that run_stream() would yield."""
    return [
        ("stage", StageEvent(stage="security", status="pass", ms=1)),
        ("stage", StageEvent(stage="glossary", status="pass", ms=5)),
        ("stage", StageEvent(stage="intent", status="pass", ms=120)),
        ("stage", StageEvent(stage="search", status="pass", ms=200)),
        ("agent", "fund"),
        ("answer_chunk", "미래에셋인디아인프라 펀드의 총보수는 연 1.2%입니다."),
        ("stage", StageEvent(stage="generate", status="pass", ms=3000)),
        ("done", {
            "sources": [],
            "subgraph": Subgraph(nodes=[
                SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product"),
            ]).model_dump(),
        }),
    ]


async def _mock_run_stream(*args, **kwargs):
    """Async generator that yields mock stream events."""
    for event in _mock_stream_events():
        yield event


class TestChatEndpoint:
    """Behavior 5-1: POST /v1/chat — 엔드포인트 등록 + ChatRequest 파싱."""

    def test_chat_endpoint_exists(self):
        from app.api.chat import router
        routes = [r.path for r in router.routes]
        assert "/v1/chat" in routes

    def test_chat_returns_200(self):
        from app.api.chat import router, _get_orchestrator
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)

        mock_orch = MagicMock()
        mock_orch.run_stream = _mock_run_stream

        app.dependency_overrides[_get_orchestrator] = lambda: mock_orch

        client = TestClient(app)
        response = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "수수료 알려줘"}]},
        )
        assert response.status_code == 200

    def test_chat_response_is_event_stream(self):
        from app.api.chat import router, _get_orchestrator
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)

        mock_orch = MagicMock()
        mock_orch.run_stream = _mock_run_stream

        app.dependency_overrides[_get_orchestrator] = lambda: mock_orch

        client = TestClient(app)
        response = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "수수료 알려줘"}]},
        )
        assert "text/event-stream" in response.headers.get("content-type", "")


class TestSSEStreaming:
    """Behavior 5-2: SSE 스트리밍 응답 — 이벤트 순서 보장."""

    def _parse_sse_events(self, response_text: str) -> list[dict]:
        """SSE 텍스트를 파싱하여 이벤트 리스트 반환."""
        events = []
        for line in response_text.strip().split("\n"):
            line = line.strip()
            if line.startswith("data: "):
                data = line[len("data: "):]
                try:
                    events.append(json.loads(data))
                except json.JSONDecodeError:
                    pass
        return events

    def test_sse_event_sequence_order(self):
        """이벤트 방출 순서: stage → agent start → agent done → answer → done."""
        from app.api.chat import router, _get_orchestrator
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)

        mock_orch = MagicMock()
        mock_orch.run_stream = _mock_run_stream

        app.dependency_overrides[_get_orchestrator] = lambda: mock_orch

        client = TestClient(app)
        response = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "수수료 알려줘"}]},
        )
        events = self._parse_sse_events(response.text)
        assert len(events) > 0

        types = [e["type"] for e in events]

        # stage events first, then agent, then answer, then done
        stage_indices = [i for i, t in enumerate(types) if t == "stage"]
        agent_indices = [i for i, t in enumerate(types) if t == "agent"]
        answer_indices = [i for i, t in enumerate(types) if t == "answer"]
        done_indices = [i for i, t in enumerate(types) if t == "done"]

        # Pre-answer stages come before agents
        pre_answer_stages = [i for i in stage_indices if i < min(agent_indices)] if agent_indices else stage_indices
        assert len(pre_answer_stages) >= 4  # security, glossary, intent, search

        # Agent events come before answer
        if agent_indices and answer_indices:
            assert max(agent_indices) < min(answer_indices)
        # Answer comes before done
        if answer_indices and done_indices:
            assert max(answer_indices) < min(done_indices)

        # done 이벤트가 마지막
        assert types[-1] == "done"

    def test_sse_contains_answer(self):
        from app.api.chat import router, _get_orchestrator
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)

        mock_orch = MagicMock()
        mock_orch.run_stream = _mock_run_stream

        app.dependency_overrides[_get_orchestrator] = lambda: mock_orch

        client = TestClient(app)
        response = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "수수료"}]},
        )
        events = self._parse_sse_events(response.text)
        answer_events = [e for e in events if e["type"] == "answer"]
        assert len(answer_events) >= 1
        full_answer = "".join(e["content"] for e in answer_events)
        assert "총보수" in full_answer

    def test_sse_strips_cite_tags(self):
        """CITE tags should be stripped as safety net."""
        async def _stream_with_cites(*args, **kwargs):
            yield ("stage", StageEvent(stage="security", status="pass", ms=0))
            yield ("answer_chunk", "총보수는 0.49%입니다. <<CITE:FUND_Fee#총보수_0.49:rate:0.49>>")
            yield ("done", {"sources": [], "subgraph": Subgraph().model_dump()})

        from app.api.chat import router, _get_orchestrator
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router)

        mock_orch = MagicMock()
        mock_orch.run_stream = _stream_with_cites

        app.dependency_overrides[_get_orchestrator] = lambda: mock_orch

        client = TestClient(app)
        response = client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "수수료"}]},
        )
        events = self._parse_sse_events(response.text)
        answer_events = [e for e in events if e["type"] == "answer"]
        full_answer = "".join(e["content"] for e in answer_events)
        assert "총보수는 0.49%" in full_answer
        assert "<<CITE" not in full_answer
