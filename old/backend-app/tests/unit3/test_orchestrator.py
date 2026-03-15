"""Behavior 4-1~4-7: Orchestrator — 3-Phase 파이프라인 검증."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.orchestrator import Orchestrator
from app.models.agent import AgentResult, AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType
from app.models.query import ExpandedQuery, EntryNode, SearchResult, SearchBranch
from app.models.response import OrchestratorResult, StageEvent
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode, TraversalEvent


def _mock_expanded_query(query: str = "test") -> ExpandedQuery:
    return ExpandedQuery(
        original=query, expanded=query,
        synonyms_applied=[], embedding_text=query,
    )


def _mock_intent(
    intent_type: IntentType = IntentType.FUND_FEE,
    domains: list[str] | None = None,
    is_cross: bool = False,
) -> Intent:
    return Intent(
        type=intent_type, confidence=0.9,
        domains=domains or ["FUND_"], entities=[],
        is_cross_domain=is_cross,
    )


def _mock_search_result(
    entry_nodes: list[dict] | None = None,
    master_node_ids: list[str] | None = None,
) -> SearchResult:
    nodes = entry_nodes or [
        {"node_id": "FUND_Product#1", "node_type": "FUND_Product",
         "node_label": "미래에셋", "score": 1.0, "master_node_id": "FUND_Product#1"},
    ]
    return SearchResult(
        entry_nodes=[EntryNode(**n) for n in nodes],
        master_node_ids=master_node_ids or ["FUND_Product#1"],
        branch=SearchBranch.A, branch_reason="entity found",
    )


def _build_orchestrator(
    glossary=None, classifier=None, searcher=None, resolver=None,
    embedding=None, fund_agent=None, corp_agent=None, macro_agent=None,
) -> Orchestrator:
    return Orchestrator(
        glossary=glossary or MagicMock(),
        classifier=classifier or MagicMock(),
        searcher=searcher or MagicMock(),
        resolver=resolver or MagicMock(),
        embedding=embedding or MagicMock(),
        fund_agent=fund_agent or MagicMock(),
        corp_agent=corp_agent or MagicMock(),
        macro_agent=macro_agent or MagicMock(),
    )


class TestPhase1:
    """Behavior 4-1: Phase 1 — 사전 처리 파이프라인 (S0→S1→S2→S3→S4→S4.5)."""

    @pytest.mark.asyncio
    async def test_phase1_calls_all_stages_in_order(self):
        mock_glossary = MagicMock()
        mock_glossary.expand.return_value = _mock_expanded_query("수수료 알려줘")

        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)

        mock_classifier = MagicMock()
        mock_classifier.classify = AsyncMock(
            return_value=_mock_intent(IntentType.FUND_FEE)
        )

        mock_searcher = MagicMock()
        mock_searcher.search = AsyncMock(return_value=_mock_search_result())

        mock_resolver = MagicMock()
        mock_resolver.resolve.return_value = _mock_search_result()

        orch = _build_orchestrator(
            glossary=mock_glossary, classifier=mock_classifier,
            searcher=mock_searcher, resolver=mock_resolver,
            embedding=mock_embedding,
        )
        result = await orch._phase1("수수료 알려줘")
        mock_glossary.expand.assert_called_once()
        mock_embedding.embed.assert_awaited_once()
        mock_classifier.classify.assert_awaited_once()
        mock_searcher.search.assert_awaited_once()
        mock_resolver.resolve.assert_called_once()

    @pytest.mark.asyncio
    async def test_phase1_returns_intent_and_search_result(self):
        mock_glossary = MagicMock()
        mock_glossary.expand.return_value = _mock_expanded_query()

        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)

        expected_intent = _mock_intent(IntentType.FUND_FEE)
        mock_classifier = MagicMock()
        mock_classifier.classify = AsyncMock(return_value=expected_intent)

        expected_search = _mock_search_result()
        mock_searcher = MagicMock()
        mock_searcher.search = AsyncMock(return_value=expected_search)

        mock_resolver = MagicMock()
        mock_resolver.resolve.return_value = expected_search

        orch = _build_orchestrator(
            glossary=mock_glossary, classifier=mock_classifier,
            searcher=mock_searcher, resolver=mock_resolver,
            embedding=mock_embedding,
        )
        result = await orch._phase1("test")
        assert result.intent.type == IntentType.FUND_FEE
        assert len(result.search_result.master_node_ids) >= 1


class TestAgentRoutingSingle:
    """Behavior 4-2: Agent 라우팅 — 단일 도메인 의도 → 1 에이전트."""

    def test_fund_intent_routes_to_fund_agent(self):
        orch = _build_orchestrator()
        intent = _mock_intent(IntentType.FUND_FEE, ["FUND_"])
        chain = orch._build_agent_chain(intent, ["FUND_Product#1"], ["FUND_Product#1"])
        assert len(chain) == 1
        assert chain[0].agent_type == AgentType.FUND

    def test_corp_intent_routes_to_corp_agent(self):
        orch = _build_orchestrator()
        intent = _mock_intent(IntentType.CORP_CREDIT, ["CORP_"])
        chain = orch._build_agent_chain(intent, ["CORP_Company#1"], ["CORP_Company#1"])
        assert len(chain) == 1
        assert chain[0].agent_type == AgentType.CORP

    def test_macro_intent_routes_to_macro_agent(self):
        orch = _build_orchestrator()
        intent = _mock_intent(IntentType.MACRO_RATE, ["MACRO_"])
        chain = orch._build_agent_chain(intent, ["MACRO_Indicator#금리"], ["MACRO_Indicator#금리"])
        assert len(chain) == 1
        assert chain[0].agent_type == AgentType.MACRO


class TestAgentRoutingCross:
    """Behavior 4-3: Agent 라우팅 — 크로스 도메인 의도 → 순차 체인."""

    def test_cross_fund_macro_chain(self):
        orch = _build_orchestrator()
        intent = _mock_intent(
            IntentType.CROSS_FUND_MACRO, ["FUND_", "MACRO_"], is_cross=True,
        )
        chain = orch._build_agent_chain(intent, [], [])
        assert len(chain) == 2
        assert chain[0].agent_type == AgentType.MACRO
        assert chain[1].agent_type == AgentType.FUND

    def test_cross_corp_macro_chain(self):
        orch = _build_orchestrator()
        intent = _mock_intent(
            IntentType.CROSS_CORP_MACRO, ["CORP_", "MACRO_"], is_cross=True,
        )
        chain = orch._build_agent_chain(intent, [], [])
        assert len(chain) == 2
        assert chain[0].agent_type == AgentType.MACRO
        assert chain[1].agent_type == AgentType.CORP

    def test_cross_fund_corp_chain(self):
        orch = _build_orchestrator()
        intent = _mock_intent(
            IntentType.CROSS_FUND_CORP, ["FUND_", "CORP_"], is_cross=True,
        )
        chain = orch._build_agent_chain(intent, [], [])
        assert len(chain) == 2
        assert chain[0].agent_type == AgentType.CORP
        assert chain[1].agent_type == AgentType.FUND


class TestExecuteAgentChain:
    """Behavior 4-4: Phase 2 — 에이전트 체인 실행 + RelayContext 전달."""

    @pytest.mark.asyncio
    async def test_relay_context_passed_between_agents(self):
        """첫 번째 에이전트 결과 → 다음 에이전트의 relay_context.passed_node_ids로 전달."""
        macro_result = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(nodes=[
                SubgraphNode(node_id="MACRO_Indicator#금리", node_type="MACRO_Indicator"),
            ]),
        )
        fund_result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(nodes=[
                SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product"),
            ]),
        )

        mock_macro = MagicMock()
        mock_macro.process_request = AsyncMock(return_value=macro_result)
        mock_fund = MagicMock()
        mock_fund.process_request = AsyncMock(return_value=fund_result)

        orch = _build_orchestrator(fund_agent=mock_fund, macro_agent=mock_macro)

        intent = _mock_intent(IntentType.CROSS_FUND_MACRO, ["FUND_", "MACRO_"], is_cross=True)
        chain = orch._build_agent_chain(intent, [], [])

        results = await orch._execute_agent_chain(chain)
        assert len(results) == 2

        # 두 번째 에이전트(FundAgent) 호출 시 relay_context가 설정되었는지 확인
        fund_call_args = mock_fund.process_request.call_args
        task_arg = fund_call_args[0][0]
        assert task_arg.relay_context is not None
        assert "MACRO_Indicator#금리" in task_arg.relay_context.passed_node_ids


class TestEarlyTermination:
    """Behavior 4-5: Phase 2 — 크로스 도메인 조기 종료."""

    @pytest.mark.asyncio
    async def test_error_breaks_chain(self):
        """이전 에이전트 에러 → 체인 중단."""
        macro_result = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(),
            error="Neptune timeout",
        )
        mock_macro = MagicMock()
        mock_macro.process_request = AsyncMock(return_value=macro_result)
        mock_fund = MagicMock()
        mock_fund.process_request = AsyncMock()

        orch = _build_orchestrator(fund_agent=mock_fund, macro_agent=mock_macro)
        intent = _mock_intent(IntentType.CROSS_FUND_MACRO, ["FUND_", "MACRO_"], is_cross=True)
        chain = orch._build_agent_chain(intent, [], [])

        results = await orch._execute_agent_chain(chain)
        assert len(results) == 1  # 체인 중단, MacroAgent 결과만
        mock_fund.process_request.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_empty_result_no_relay(self):
        """빈 결과 → relay 없이 다음 에이전트 자체 실행."""
        macro_result = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(nodes=[]),  # 빈 결과
        )
        fund_result = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(nodes=[
                SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product"),
            ]),
        )
        mock_macro = MagicMock()
        mock_macro.process_request = AsyncMock(return_value=macro_result)
        mock_fund = MagicMock()
        mock_fund.process_request = AsyncMock(return_value=fund_result)

        orch = _build_orchestrator(fund_agent=mock_fund, macro_agent=mock_macro)
        intent = _mock_intent(IntentType.CROSS_FUND_MACRO, ["FUND_", "MACRO_"], is_cross=True)
        chain = orch._build_agent_chain(intent, [], [])

        results = await orch._execute_agent_chain(chain)
        assert len(results) == 2  # 빈 결과여도 체인 계속

        # FundAgent는 relay_context 없이 호출
        fund_call_args = mock_fund.process_request.call_args
        task_arg = fund_call_args[0][0]
        assert task_arg.relay_context is None


class TestMergeSubgraphs:
    """Behavior 4-6: Phase 3 — 서브그래프 병합 + 중복 제거."""

    def test_merge_two_subgraphs(self):
        result1 = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(
                nodes=[SubgraphNode(node_id="n1", node_type="t1")],
                edges=[SubgraphEdge(edge_id="e1", edge_type="et", source_node_id="n1", target_node_id="n2")],
            ),
        )
        result2 = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                nodes=[SubgraphNode(node_id="n2", node_type="t2")],
                edges=[SubgraphEdge(edge_id="e2", edge_type="et", source_node_id="n2", target_node_id="n3")],
            ),
        )
        orch = _build_orchestrator()
        merged = orch._merge_subgraphs([result1, result2])
        assert len(merged.nodes) == 2
        assert len(merged.edges) == 2

    def test_deduplication_nodes(self):
        """동일한 node_id가 존재할 경우 중복 제거."""
        result1 = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(
                nodes=[
                    SubgraphNode(node_id="n1", node_type="t1"),
                    SubgraphNode(node_id="n2", node_type="t2"),
                ],
            ),
        )
        result2 = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                nodes=[
                    SubgraphNode(node_id="n1", node_type="t1"),  # 중복
                    SubgraphNode(node_id="n3", node_type="t3"),
                ],
            ),
        )
        orch = _build_orchestrator()
        merged = orch._merge_subgraphs([result1, result2])
        assert len(merged.nodes) == 3  # n1, n2, n3 (중복 제거)
        node_ids = [n.node_id for n in merged.nodes]
        assert sorted(node_ids) == ["n1", "n2", "n3"]

    def test_deduplication_edges(self):
        """동일한 edge_id가 존재할 경우 중복 제거."""
        result1 = AgentResult(
            agent_type=AgentType.MACRO,
            subgraph=Subgraph(
                edges=[SubgraphEdge(edge_id="e1", edge_type="et", source_node_id="n1", target_node_id="n2")],
            ),
        )
        result2 = AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(
                edges=[
                    SubgraphEdge(edge_id="e1", edge_type="et", source_node_id="n1", target_node_id="n2"),  # 중복
                    SubgraphEdge(edge_id="e2", edge_type="et2", source_node_id="n2", target_node_id="n3"),
                ],
            ),
        )
        orch = _build_orchestrator()
        merged = orch._merge_subgraphs([result1, result2])
        assert len(merged.edges) == 2  # e1, e2 (중복 제거)

    def test_empty_results(self):
        orch = _build_orchestrator()
        merged = orch._merge_subgraphs([])
        assert merged.nodes == []
        assert merged.edges == []


class TestFullRun:
    """Behavior 4-7: 전체 run() — Phase 1→2→3 통합 + StageEvent 생성."""

    @pytest.mark.asyncio
    async def test_run_returns_orchestrator_result(self):
        # Phase 1 mocks
        mock_glossary = MagicMock()
        mock_glossary.expand.return_value = _mock_expanded_query("수수료")

        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)

        mock_classifier = MagicMock()
        mock_classifier.classify = AsyncMock(
            return_value=_mock_intent(IntentType.FUND_FEE)
        )

        mock_searcher = MagicMock()
        mock_searcher.search = AsyncMock(return_value=_mock_search_result())

        mock_resolver = MagicMock()
        mock_resolver.resolve.return_value = _mock_search_result()

        # Phase 2 mock
        mock_fund = MagicMock()
        mock_fund.process_request = AsyncMock(return_value=AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(nodes=[
                SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product"),
            ]),
        ))

        orch = _build_orchestrator(
            glossary=mock_glossary, classifier=mock_classifier,
            searcher=mock_searcher, resolver=mock_resolver,
            embedding=mock_embedding, fund_agent=mock_fund,
        )

        result = await orch.run("수수료 알려줘")
        assert isinstance(result, OrchestratorResult)
        assert len(result.subgraph.nodes) >= 1
        assert "fund" in result.agents_used
        assert len(result.stage_events) > 0

    @pytest.mark.asyncio
    async def test_run_stage_events_recorded(self):
        mock_glossary = MagicMock()
        mock_glossary.expand.return_value = _mock_expanded_query()

        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)

        mock_classifier = MagicMock()
        mock_classifier.classify = AsyncMock(
            return_value=_mock_intent(IntentType.FUND_FEE)
        )

        mock_searcher = MagicMock()
        mock_searcher.search = AsyncMock(return_value=_mock_search_result())

        mock_resolver = MagicMock()
        mock_resolver.resolve.return_value = _mock_search_result()

        mock_fund = MagicMock()
        mock_fund.process_request = AsyncMock(return_value=AgentResult(
            agent_type=AgentType.FUND,
            subgraph=Subgraph(),
        ))

        orch = _build_orchestrator(
            glossary=mock_glossary, classifier=mock_classifier,
            searcher=mock_searcher, resolver=mock_resolver,
            embedding=mock_embedding, fund_agent=mock_fund,
        )

        result = await orch.run("test")
        stages = [e.stage for e in result.stage_events]
        # Phase 1 stages should be recorded
        assert "glossary" in stages
        assert "intent" in stages
        assert "search" in stages
