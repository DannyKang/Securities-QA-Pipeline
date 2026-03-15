"""Unit 6 RbacFilter — TDD Tests."""

import pytest

from app.models.security import RbacScope
from app.models.agent import AgentTask, AgentType
from app.models.intent import Intent, IntentType
from app.models.traversal import Subgraph, SubgraphNode, SubgraphEdge
from app.core.rbac_filter import RbacFilter, RBAC_SCOPES, ALL_NODE_TYPES, INVESTOR_NODE_TYPES


# ── Behavior 3-1: RBAC_SCOPES 페르소나 매핑 ──


class TestRbacScopes:
    def test_all_node_types_count(self):
        assert len(ALL_NODE_TYPES) == 23

    def test_investor_node_types_count(self):
        """investor: FUND_(10) + MACRO_(7) = 17."""
        assert len(INVESTOR_NODE_TYPES) == 17

    def test_investor_excludes_corp(self):
        for nt in INVESTOR_NODE_TYPES:
            assert not nt.startswith("CORP_")

    def test_analyst_scope(self):
        scope = RBAC_SCOPES["analyst"]
        assert scope.accessible_node_types == ALL_NODE_TYPES
        assert set(scope.accessible_domains) == {"FUND_", "CORP_", "MACRO_"}
        assert scope.can_view_trace is True
        assert scope.can_view_sources is True

    def test_investor_scope(self):
        scope = RBAC_SCOPES["investor"]
        assert scope.accessible_node_types == INVESTOR_NODE_TYPES
        assert set(scope.accessible_domains) == {"FUND_", "MACRO_"}
        assert scope.can_view_trace is True

    def test_compliance_scope(self):
        scope = RBAC_SCOPES["compliance"]
        assert scope.accessible_node_types == ALL_NODE_TYPES
        assert set(scope.accessible_domains) == {"FUND_", "CORP_", "MACRO_"}
        assert scope.can_view_trace is True

    def test_presenter_scope(self):
        scope = RBAC_SCOPES["presenter"]
        assert scope.accessible_node_types == ALL_NODE_TYPES
        assert scope.can_view_trace is True


# ── Behavior 3-2: get_scope — 미등록 페르소나 기본값 ──


class TestGetScope:
    def setup_method(self):
        self.rbac = RbacFilter()

    def test_known_persona(self):
        scope = self.rbac.get_scope("analyst")
        assert scope == RBAC_SCOPES["analyst"]

    def test_unknown_persona_defaults_investor(self):
        scope = self.rbac.get_scope("unknown_persona")
        assert scope == RBAC_SCOPES["investor"]


# ── Behavior 3-3: filter_agent_chain — 에이전트 라우팅 차단 ──


def _make_task(agent_type: AgentType) -> AgentTask:
    return AgentTask(
        agent_type=agent_type,
        intent=Intent(
            type=IntentType.FUND_FEE, confidence=0.95,
            domains=["FUND_"], entities=[],
        ),
        entry_node_ids=["n1"],
        master_node_ids=["m1"],
    )


class TestFilterAgentChain:
    def setup_method(self):
        self.rbac = RbacFilter()

    def test_investor_blocks_corp(self):
        chain = [
            _make_task(AgentType.FUND),
            _make_task(AgentType.CORP),
            _make_task(AgentType.MACRO),
        ]
        filtered = self.rbac.filter_agent_chain("investor", chain)
        agent_types = [t.agent_type for t in filtered]
        assert AgentType.CORP not in agent_types
        assert AgentType.FUND in agent_types
        assert AgentType.MACRO in agent_types
        assert len(filtered) == 2

    def test_analyst_keeps_all(self):
        chain = [
            _make_task(AgentType.FUND),
            _make_task(AgentType.CORP),
            _make_task(AgentType.MACRO),
        ]
        filtered = self.rbac.filter_agent_chain("analyst", chain)
        assert len(filtered) == 3


# ── Behavior 3-4: filter_subgraph — 노드 타입 필터링 ──


def _make_subgraph() -> Subgraph:
    """FUND_Product, FUND_Class, CORP_Company, FUND_Holding 혼합 서브그래프."""
    return Subgraph(
        nodes=[
            SubgraphNode(node_id="fp1", node_type="FUND_Product", properties={"name": "테스트펀드"}),
            SubgraphNode(node_id="fc1", node_type="FUND_Class", properties={"class_name": "A"}),
            SubgraphNode(node_id="cc1", node_type="CORP_Company", properties={"name": "삼성전자"}),
            SubgraphNode(node_id="fh1", node_type="FUND_Holding", properties={"company_name": "삼성전자"}),
        ],
        edges=[
            SubgraphEdge(edge_id="e1", edge_type="HAS_CLASS", source_node_id="fp1", target_node_id="fc1"),
            SubgraphEdge(edge_id="e2", edge_type="HAS_HOLDING", source_node_id="fp1", target_node_id="fh1"),
            SubgraphEdge(edge_id="e3", edge_type="REFERS_TO", source_node_id="fh1", target_node_id="cc1"),
        ],
    )


class TestFilterSubgraph:
    def setup_method(self):
        self.rbac = RbacFilter()

    def test_investor_removes_corp_nodes(self):
        sg = _make_subgraph()
        filtered = self.rbac.filter_subgraph("investor", sg)
        node_types = {n.node_type for n in filtered.nodes}
        assert "CORP_Company" not in node_types
        assert "FUND_Product" in node_types
        assert "FUND_Class" in node_types
        assert "FUND_Holding" in node_types
        assert len(filtered.nodes) == 3

    def test_analyst_keeps_all_nodes(self):
        sg = _make_subgraph()
        filtered = self.rbac.filter_subgraph("analyst", sg)
        assert len(filtered.nodes) == 4
        assert len(filtered.edges) == 3


# ── Behavior 3-5: 엣지 보존 + 브릿지 엣지 소거 (TDD 피드백 #1) ──


class TestFilterSubgraphEdges:
    def setup_method(self):
        self.rbac = RbacFilter()

    def test_edges_both_visible(self):
        """양쪽 노드 모두 visible인 엣지만 유지."""
        sg = _make_subgraph()
        filtered = self.rbac.filter_subgraph("investor", sg)
        edge_ids = {e.edge_id for e in filtered.edges}
        # e1: fp1→fc1 (FUND→FUND) 유지
        assert "e1" in edge_ids
        # e2: fp1→fh1 (FUND→FUND) 유지
        assert "e2" in edge_ids

    def test_bridge_edge_dangling_removed(self):
        """TDD 피드백 #1: 브릿지 엣지(REFERS_TO: FUND_Holding→CORP_Company)
        — CORP_Company 필터링 시 Dangling 브릿지 엣지 소거."""
        sg = _make_subgraph()
        filtered = self.rbac.filter_subgraph("investor", sg)
        edge_ids = {e.edge_id for e in filtered.edges}
        # e3: fh1→cc1 (FUND→CORP) — CORP_Company 제거됨 → 엣지도 제거
        assert "e3" not in edge_ids
        assert len(filtered.edges) == 2
