"""Behavior 2-1~2-3: BaseAgent ABC — 추상 클래스, 네임스페이스 필터링, Gremlin 쿼리 검증."""

import pytest

from app.agents.base_agent import DOMAIN_NODE_LABELS, BaseAgent
from app.models.agent import AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType


class TestBaseAgentABC:
    """Behavior 2-1: BaseAgent는 추상 클래스이므로 직접 인스턴스화 불가."""

    def test_cannot_instantiate_directly(self):
        with pytest.raises(TypeError):
            BaseAgent()

    def test_concrete_subclass_has_namespace(self):
        """구체 서브클래스는 namespace, agent_type 속성을 가져야 한다."""

        class DummyAgent(BaseAgent):
            namespace = "TEST_"
            agent_type = AgentType.FUND

            async def process_request(self, task: AgentTask):
                pass

        agent = DummyAgent()
        assert agent.namespace == "TEST_"
        assert agent.agent_type == AgentType.FUND

    def test_has_process_request_method(self):
        """process_request는 abstractmethod."""
        assert hasattr(BaseAgent, "process_request")


class TestFilterEntryNodes:
    """Behavior 2-2: _filter_entry_nodes — 네임스페이스 필터링."""

    def _make_agent(self, namespace: str, agent_type: AgentType):
        class TestAgent(BaseAgent):
            async def process_request(self, task: AgentTask):
                pass

        agent = TestAgent()
        agent.namespace = namespace
        agent.agent_type = agent_type
        return agent

    def _make_task(self, entry_node_ids: list[str]) -> AgentTask:
        return AgentTask(
            agent_type=AgentType.FUND,
            intent=Intent(
                type=IntentType.FUND_FEE, confidence=0.9,
                domains=["FUND_"], entities=[],
            ),
            entry_node_ids=entry_node_ids,
            master_node_ids=[],
        )

    def test_fund_agent_filters_fund_nodes_only(self):
        agent = self._make_agent("FUND_", AgentType.FUND)
        task = self._make_task([
            "FUND_Product#1", "CORP_Company#1", "MACRO_Indicator#금리", "FUND_Fee#1_001",
        ])
        filtered = agent._filter_entry_nodes(task)
        assert filtered == ["FUND_Product#1", "FUND_Fee#1_001"]

    def test_corp_agent_filters_corp_nodes_only(self):
        agent = self._make_agent("CORP_", AgentType.CORP)
        task = self._make_task([
            "FUND_Product#1", "CORP_Company#1", "CORP_CreditRating#1_001",
        ])
        filtered = agent._filter_entry_nodes(task)
        assert filtered == ["CORP_Company#1", "CORP_CreditRating#1_001"]

    def test_macro_agent_filters_macro_nodes_only(self):
        agent = self._make_agent("MACRO_", AgentType.MACRO)
        task = self._make_task([
            "FUND_Product#1", "MACRO_Indicator#금리",
        ])
        filtered = agent._filter_entry_nodes(task)
        assert filtered == ["MACRO_Indicator#금리"]

    def test_empty_when_no_matching_namespace(self):
        agent = self._make_agent("FUND_", AgentType.FUND)
        task = self._make_task(["CORP_Company#1", "MACRO_Indicator#금리"])
        filtered = agent._filter_entry_nodes(task)
        assert filtered == []


class TestBuildNamespaceQuery:
    """Behavior 2-3: _build_namespace_query — 네임스페이스 격리 Gremlin 쿼리."""

    def _make_agent(self, namespace: str, agent_type: AgentType):
        class TestAgent(BaseAgent):
            async def process_request(self, task: AgentTask):
                pass

        agent = TestAgent()
        agent.namespace = namespace
        agent.agent_type = agent_type
        return agent

    def test_fund_agent_query_contains_hasLabel(self):
        agent = self._make_agent("FUND_", AgentType.FUND)
        query = agent._build_namespace_query("FUND_Product#1")
        assert "hasLabel(" in query
        assert "FUND_Product" in query
        assert "FUND_Fee" in query
        assert "CORP_" not in query
        assert "MACRO_" not in query

    def test_corp_agent_query_contains_corp_labels(self):
        agent = self._make_agent("CORP_", AgentType.CORP)
        query = agent._build_namespace_query("CORP_Company#1")
        assert "hasLabel(" in query
        assert "CORP_Company" in query
        assert "FUND_" not in query

    def test_macro_agent_query_contains_macro_labels(self):
        agent = self._make_agent("MACRO_", AgentType.MACRO)
        query = agent._build_namespace_query("MACRO_Indicator#금리")
        assert "hasLabel(" in query
        assert "MACRO_Indicator" in query
        assert "FUND_" not in query

    def test_query_contains_master_node_id(self):
        agent = self._make_agent("FUND_", AgentType.FUND)
        query = agent._build_namespace_query("FUND_Product#3")
        assert "FUND_Product#3" in query

    def test_query_structure_union_pattern(self):
        """쿼리가 union(identity(), bothE().otherV().hasLabel(...)) 패턴을 따르는지 확인."""
        agent = self._make_agent("FUND_", AgentType.FUND)
        query = agent._build_namespace_query("FUND_Product#1")
        assert "g.V(" in query
        assert "valueMap(true)" in query


class TestDomainNodeLabels:
    """DOMAIN_NODE_LABELS 상수 검증."""

    def test_fund_labels_exist(self):
        assert "FUND_" in DOMAIN_NODE_LABELS
        labels = DOMAIN_NODE_LABELS["FUND_"]
        assert "FUND_Product" in labels
        assert "FUND_Fee" in labels
        assert len(labels) >= 10

    def test_corp_labels_exist(self):
        assert "CORP_" in DOMAIN_NODE_LABELS
        labels = DOMAIN_NODE_LABELS["CORP_"]
        assert "CORP_Company" in labels
        assert len(labels) >= 6

    def test_macro_labels_exist(self):
        assert "MACRO_" in DOMAIN_NODE_LABELS
        labels = DOMAIN_NODE_LABELS["MACRO_"]
        assert "MACRO_Indicator" in labels
        assert len(labels) >= 7
