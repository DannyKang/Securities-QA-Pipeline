"""Behavior 3-1~3-5: Domain Agents — FundAgent, CorpAgent, MacroAgent 검증."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.fund_agent import FundAgent
from app.agents.corp_agent import CorpAgent
from app.agents.macro_agent import MacroAgent
from app.models.agent import AgentResult, AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType
from app.models.traversal import Subgraph


def _make_task(
    agent_type: AgentType,
    intent_type: IntentType,
    domains: list[str],
    entry_node_ids: list[str],
    master_node_ids: list[str],
    relay_context: RelayContext | None = None,
) -> AgentTask:
    return AgentTask(
        agent_type=agent_type,
        intent=Intent(type=intent_type, confidence=0.9, domains=domains, entities=[]),
        entry_node_ids=entry_node_ids,
        master_node_ids=master_node_ids,
        relay_context=relay_context,
    )


def _mock_neptune_response(node_id: str, node_type: str, props: dict | None = None):
    """Neptune valueMap(true) 스타일 응답을 시뮬레이션."""
    base = {"T.id": node_id, "T.label": node_type}
    if props:
        base.update(props)
    return base


class TestFundAgent:
    """Behavior 3-1: FundAgent — FUND_ 네임스페이스 + process_request()."""

    def test_namespace(self):
        mock_neptune = MagicMock()
        agent = FundAgent(neptune=mock_neptune)
        assert agent.namespace == "FUND_"
        assert agent.agent_type == AgentType.FUND

    @pytest.mark.asyncio
    async def test_process_request_returns_agent_result(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#1", "FUND_Product", {"name": "미래에셋"}),
            _mock_neptune_response("FUND_Fee#1_001", "FUND_Fee", {"fee_type": "총보수"}),
        ])
        agent = FundAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.FUND, IntentType.FUND_FEE, ["FUND_"],
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )
        result = await agent.process_request(task)
        assert isinstance(result, AgentResult)
        assert result.agent_type == AgentType.FUND
        assert len(result.subgraph.nodes) >= 1
        assert result.error is None

    @pytest.mark.asyncio
    async def test_neptune_query_called(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#1", "FUND_Product"),
        ])
        agent = FundAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.FUND, IntentType.FUND_FEE, ["FUND_"],
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )
        await agent.process_request(task)
        mock_neptune.execute.assert_awaited()


class TestCorpAgent:
    """Behavior 3-2: CorpAgent — CORP_ 네임스페이스 + process_request()."""

    def test_namespace(self):
        mock_neptune = MagicMock()
        agent = CorpAgent(neptune=mock_neptune)
        assert agent.namespace == "CORP_"
        assert agent.agent_type == AgentType.CORP

    @pytest.mark.asyncio
    async def test_process_request_returns_agent_result(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(return_value=[
            _mock_neptune_response("CORP_Company#1", "CORP_Company", {"name": "대한항공"}),
        ])
        agent = CorpAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.CORP, IntentType.CORP_CREDIT, ["CORP_"],
            entry_node_ids=["CORP_Company#1"],
            master_node_ids=["CORP_Company#1"],
        )
        result = await agent.process_request(task)
        assert isinstance(result, AgentResult)
        assert result.agent_type == AgentType.CORP
        assert result.error is None


class TestMacroAgent:
    """Behavior 3-3: MacroAgent — MACRO_ 네임스페이스 + process_request()."""

    def test_namespace(self):
        mock_neptune = MagicMock()
        agent = MacroAgent(neptune=mock_neptune)
        assert agent.namespace == "MACRO_"
        assert agent.agent_type == AgentType.MACRO

    @pytest.mark.asyncio
    async def test_process_request_returns_agent_result(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(return_value=[
            _mock_neptune_response("MACRO_Indicator#금리", "MACRO_Indicator"),
        ])
        agent = MacroAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.MACRO, IntentType.MACRO_RATE, ["MACRO_"],
            entry_node_ids=["MACRO_Indicator#금리"],
            master_node_ids=["MACRO_Indicator#금리"],
        )
        result = await agent.process_request(task)
        assert isinstance(result, AgentResult)
        assert result.agent_type == AgentType.MACRO
        assert result.error is None


class TestRelayContext:
    """Behavior 3-4: RelayContext 수신 — relay_context.passed_node_ids 추가 탐색."""

    @pytest.mark.asyncio
    async def test_relay_context_triggers_additional_traversal(self):
        mock_neptune = MagicMock()
        # master_node_ids 쿼리 응답 + relay passed_node_ids 쿼리 응답 + edge 쿼리 응답
        mock_neptune.execute = AsyncMock(side_effect=[
            [_mock_neptune_response("FUND_Product#1", "FUND_Product")],
            [_mock_neptune_response("MACRO_Indicator#금리", "MACRO_Indicator")],
            [],  # edge query returns no edges
        ])
        agent = FundAgent(neptune=mock_neptune)
        relay = RelayContext(
            passed_node_ids=["MACRO_Indicator#금리"],
            reasoning="금리 관련 탐색 결과",
            source_agent="macro",
        )
        task = _make_task(
            AgentType.FUND, IntentType.CROSS_FUND_MACRO, ["FUND_", "MACRO_"],
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
            relay_context=relay,
        )
        result = await agent.process_request(task)
        # relay passed_node_ids에 대해서도 쿼리 실행 → execute 최소 2회 호출
        assert mock_neptune.execute.await_count >= 2
        assert result.relay_context is not None
        assert result.relay_context.source_agent == "macro"

    @pytest.mark.asyncio
    async def test_no_relay_context_single_traversal(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#1", "FUND_Product"),
        ])
        agent = FundAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.FUND, IntentType.FUND_FEE, ["FUND_"],
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )
        result = await agent.process_request(task)
        # relay 없으면 master_node_ids에 대해서만 쿼리 → 1회
        assert mock_neptune.execute.await_count == 1
        assert result.relay_context is None


class TestNeptuneErrorHandling:
    """Behavior 3-5: Neptune 에러 핸들링 — AgentResult.error 반환, 예외 전파 없음."""

    @pytest.mark.asyncio
    async def test_neptune_error_returns_error_result(self):
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(side_effect=Exception("Neptune connection timeout"))
        agent = FundAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.FUND, IntentType.FUND_FEE, ["FUND_"],
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )
        result = await agent.process_request(task)
        assert result.error is not None
        assert "Neptune" in result.error or "timeout" in result.error.lower() or len(result.error) > 0
        assert result.subgraph.nodes == []

    @pytest.mark.asyncio
    async def test_neptune_error_no_exception_propagation(self):
        """Neptune 에러 시 예외가 전파되지 않고 AgentResult로 캡슐화되는지 확인."""
        mock_neptune = MagicMock()
        mock_neptune.execute = AsyncMock(side_effect=ConnectionError("Connection refused"))
        agent = CorpAgent(neptune=mock_neptune)
        task = _make_task(
            AgentType.CORP, IntentType.CORP_CREDIT, ["CORP_"],
            entry_node_ids=["CORP_Company#1"],
            master_node_ids=["CORP_Company#1"],
        )
        # Should NOT raise
        result = await agent.process_request(task)
        assert isinstance(result, AgentResult)
        assert result.error is not None
