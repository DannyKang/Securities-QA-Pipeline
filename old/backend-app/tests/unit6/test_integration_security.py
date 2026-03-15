"""Unit 6 Integration Tests — Security Gateway E2E."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.core.orchestrator import Orchestrator
from app.core.security_filter import SecurityFilter, SECURITY_BLOCKED_RESPONSE
from app.core.rbac_filter import RbacFilter, RBAC_SCOPES
from app.models.agent import AgentResult, AgentType
from app.models.intent import Intent, IntentType
from app.models.query import EntryNode, SearchBranch, SearchResult
from app.models.security import BlockedReason
from app.models.traversal import Subgraph, SubgraphNode, SubgraphEdge


def _build_orchestrator() -> Orchestrator:
    return Orchestrator(
        glossary=MagicMock(),
        classifier=MagicMock(),
        searcher=MagicMock(),
        resolver=MagicMock(),
        embedding=MagicMock(),
        fund_agent=MagicMock(),
        corp_agent=MagicMock(),
        macro_agent=MagicMock(),
        security_filter=SecurityFilter(),
        rbac_filter=RbacFilter(),
    )


def _setup_phase1(orch: Orchestrator, intent: Intent):
    """Phase 1 파이프라인 mock 설정."""
    search_result = SearchResult(
        entry_nodes=[EntryNode(node_id="fp1", node_type="FUND_Product", node_label="테스트", score=0.9)],
        master_node_ids=["fp1"],
        branch=SearchBranch.A, branch_reason="test",
    )
    orch._glossary.expand.return_value = MagicMock(embedding_text="test")
    orch._embedding.embed = AsyncMock(return_value=[0.1] * 10)
    orch._classifier.classify = AsyncMock(return_value=intent)
    orch._searcher.search = AsyncMock(return_value=search_result)
    orch._resolver.resolve.return_value = search_result


# ── Integration 5-1: Gremlin Injection → 차단 E2E ──


class TestIntegrationGremlinBlocked:
    @pytest.mark.asyncio
    async def test_gremlin_injection_e2e(self):
        orch = _build_orchestrator()

        result = await orch.run("g.V().drop()", persona="analyst")

        assert result.answer == SECURITY_BLOCKED_RESPONSE
        assert result.subgraph.nodes == []
        # stage_event: security/blocked
        sec = [e for e in result.stage_events if e.stage == "security"]
        assert len(sec) == 1
        assert sec[0].status == "blocked"
        assert "gremlin_injection" in sec[0].detail
        # rbac_scope 포함
        assert result.rbac_scope is not None
        assert result.rbac_scope == RBAC_SCOPES["analyst"]


# ── Integration 5-2: investor + RBAC 필터링 E2E ──


class TestIntegrationInvestorRbac:
    @pytest.mark.asyncio
    async def test_investor_rbac_filtering_e2e(self):
        orch = _build_orchestrator()

        intent = Intent(
            type=IntentType.CROSS_FUND_CORP, confidence=0.9,
            domains=["FUND_", "CORP_"], entities=[],
            is_cross_domain=True,
        )
        _setup_phase1(orch, intent)

        # FUND agent: FUND + CORP 노드 반환 (크로스 도메인)
        fund_result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                nodes=[
                    SubgraphNode(node_id="fp1", node_type="FUND_Product"),
                    SubgraphNode(node_id="fh1", node_type="FUND_Holding"),
                    SubgraphNode(node_id="cc1", node_type="CORP_Company"),
                ],
                edges=[
                    SubgraphEdge(edge_id="e1", edge_type="HAS_HOLDING", source_node_id="fp1", target_node_id="fh1"),
                    SubgraphEdge(edge_id="e2", edge_type="REFERS_TO", source_node_id="fh1", target_node_id="cc1"),
                ],
            ),
        )
        orch._agents[AgentType.FUND].process_request = AsyncMock(return_value=fund_result)
        orch._agents[AgentType.CORP].process_request = AsyncMock()

        result = await orch.run("펀드 투자 기업 분석", persona="investor")

        # CORP agent 미호출 (filter_agent_chain)
        orch._agents[AgentType.CORP].process_request.assert_not_called()
        # CORP 노드 제거 (filter_subgraph)
        node_types = {n.node_type for n in result.subgraph.nodes}
        assert "CORP_Company" not in node_types
        assert "FUND_Product" in node_types
        assert "FUND_Holding" in node_types
        # 브릿지 엣지 제거
        edge_types = {e.edge_type for e in result.subgraph.edges}
        assert "REFERS_TO" not in edge_types
        assert "HAS_HOLDING" in edge_types
        # rbac_scope
        assert result.rbac_scope == RBAC_SCOPES["investor"]
        assert "CORP_" not in result.rbac_scope.accessible_domains


# ── Integration 5-3: analyst 전체 접근 E2E ──


class TestIntegrationAnalystFullAccess:
    @pytest.mark.asyncio
    async def test_analyst_full_access_e2e(self):
        orch = _build_orchestrator()

        intent = Intent(
            type=IntentType.CROSS_FUND_CORP, confidence=0.9,
            domains=["FUND_", "CORP_"], entities=[],
            is_cross_domain=True,
        )
        _setup_phase1(orch, intent)

        # CORP + FUND agents 모두 결과 반환
        corp_result = AgentResult(
            agent_type=AgentType.CORP,
            subgraph=Subgraph(
                nodes=[SubgraphNode(node_id="cc1", node_type="CORP_Company")],
            ),
        )
        fund_result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                nodes=[SubgraphNode(node_id="fp1", node_type="FUND_Product")],
            ),
        )
        orch._agents[AgentType.CORP].process_request = AsyncMock(return_value=corp_result)
        orch._agents[AgentType.FUND].process_request = AsyncMock(return_value=fund_result)

        result = await orch.run("펀드 투자 기업 분석", persona="analyst")

        # 전체 노드 유지
        node_types = {n.node_type for n in result.subgraph.nodes}
        assert "CORP_Company" in node_types
        assert "FUND_Product" in node_types
        # rbac_scope — analyst
        assert result.rbac_scope == RBAC_SCOPES["analyst"]
        assert result.rbac_scope.can_view_trace is True


# ── Integration 5-4: False Positive 방지 E2E ──


class TestIntegrationFalsePositive:
    @pytest.mark.asyncio
    async def test_drop_method_not_blocked_e2e(self):
        """'파이썬에서 .drop() 메서드 사용법' → SecurityFilter 통과 → 정상 파이프라인."""
        orch = _build_orchestrator()

        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.8,
            domains=["FUND_"], entities=[],
        )
        _setup_phase1(orch, intent)

        fund_result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                nodes=[SubgraphNode(node_id="fp1", node_type="FUND_Product")],
            ),
        )
        orch._agents[AgentType.FUND].process_request = AsyncMock(return_value=fund_result)

        result = await orch.run(
            "파이썬에서 .drop() 메서드 사용법", persona="analyst",
        )

        # 차단되지 않음 — 정상 파이프라인 실행
        assert result.answer != SECURITY_BLOCKED_RESPONSE
        # stage_events에 security/blocked 없음
        blocked = [e for e in result.stage_events if e.status == "blocked"]
        assert len(blocked) == 0
        # 서브그래프 정상
        assert len(result.subgraph.nodes) == 1
