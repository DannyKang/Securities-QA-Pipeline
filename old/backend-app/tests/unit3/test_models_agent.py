"""Behavior 1-1: Agent 모델 — AgentType, RelayContext, AgentTask, AgentResult 검증."""

from app.models.agent import AgentResult, AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType
from app.models.traversal import Subgraph, SubgraphNode, TraversalEvent


class TestAgentType:
    """AgentType enum 3종 검증."""

    def test_fund_value(self):
        assert AgentType.FUND.value == "fund"

    def test_corp_value(self):
        assert AgentType.CORP.value == "corp"

    def test_macro_value(self):
        assert AgentType.MACRO.value == "macro"

    def test_enum_count(self):
        assert len(AgentType) == 3


class TestRelayContext:
    """RelayContext 생성 및 필드 검증."""

    def test_default_values(self):
        ctx = RelayContext()
        assert ctx.passed_node_ids == []
        assert ctx.reasoning == ""
        assert ctx.source_agent == ""

    def test_with_data(self):
        ctx = RelayContext(
            passed_node_ids=["CORP_Industry#항공운송업"],
            reasoning="금리 상승의 부정적 영향 타겟",
            source_agent="macro",
        )
        assert len(ctx.passed_node_ids) == 1
        assert "항공운송업" in ctx.passed_node_ids[0]
        assert ctx.source_agent == "macro"


class TestAgentTask:
    """AgentTask 생성 및 필드 검증."""

    def test_create_task(self):
        intent = Intent(
            type=IntentType.FUND_FEE,
            confidence=0.9,
            domains=["FUND_"],
            entities=[],
        )
        task = AgentTask(
            agent_type=AgentType.FUND,
            intent=intent,
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )
        assert task.agent_type == AgentType.FUND
        assert task.intent.type == IntentType.FUND_FEE
        assert task.entry_node_ids == ["FUND_Product#1"]

    def test_relay_context_default_none(self):
        intent = Intent(
            type=IntentType.CORP_CREDIT,
            confidence=0.8,
            domains=["CORP_"],
            entities=[],
        )
        task = AgentTask(
            agent_type=AgentType.CORP,
            intent=intent,
            entry_node_ids=[],
            master_node_ids=[],
        )
        assert task.relay_context is None

    def test_relay_context_set(self):
        intent = Intent(
            type=IntentType.CROSS_FUND_MACRO,
            confidence=0.85,
            domains=["FUND_", "MACRO_"],
            entities=[],
        )
        ctx = RelayContext(
            passed_node_ids=["MACRO_Indicator#금리"],
            reasoning="금리 관련 탐색 결과",
            source_agent="macro",
        )
        task = AgentTask(
            agent_type=AgentType.FUND,
            intent=intent,
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
            relay_context=ctx,
        )
        assert task.relay_context is not None
        assert task.relay_context.source_agent == "macro"


class TestAgentResult:
    """AgentResult 생성 및 필드 검증."""

    def test_create_minimal_result(self):
        result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(),
        )
        assert result.agent_type == AgentType.FUND
        assert result.subgraph.nodes == []
        assert result.traversal_events == []
        assert result.query_source == "template"
        assert result.retry_count == 0
        assert result.relay_context is None
        assert result.error is None

    def test_result_with_error(self):
        result = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(),
            error="Neptune connection timeout",
        )
        assert result.error == "Neptune connection timeout"

    def test_result_with_subgraph(self):
        nodes = [SubgraphNode(node_id="FUND_Fee#1", node_type="FUND_Fee")]
        sg = Subgraph(nodes=nodes)
        result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=sg,
            query_source="dynamic_validated",
            retry_count=1,
        )
        assert len(result.subgraph.nodes) == 1
        assert result.query_source == "dynamic_validated"
        assert result.retry_count == 1
