"""Integration 6-1~6-3: 전체 파이프라인 E2E 검증.

Phase 1 → Phase 2 → Phase 3 통합 (mock OpenSearch + Neptune + Bedrock).
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.corp_agent import CorpAgent
from app.agents.fund_agent import FundAgent
from app.agents.macro_agent import MacroAgent
from app.core.entry_resolver import EntryResolver
from app.core.glossary_expander import GlossaryExpander
from app.core.hybrid_searcher import HybridSearcher
from app.core.intent_classifier import IntentClassifier
from app.core.orchestrator import Orchestrator
from app.models.response import OrchestratorResult


def _mock_os_hit(node_id, node_type, node_label, doc_id="doc1", master_node_id="", score=1.0):
    return {
        "node_id": node_id, "node_type": node_type, "node_label": node_label,
        "score": score, "text_content": f"{node_type}: {node_label}",
        "document_id": doc_id, "master_node_id": master_node_id,
    }


def _mock_neptune_response(node_id: str, node_type: str, props: dict | None = None):
    base = {"T.id": node_id, "T.label": node_type}
    if props:
        base.update(props)
    return base


class TestSingleDomainE2E:
    """Integration 6-1: FUND_FEE 의도 → Phase 1 → FundAgent → Phase 3 → OrchestratorResult."""

    @pytest.mark.asyncio
    async def test_fund_fee_e2e_pipeline(self):
        # ── Phase 1 Setup ──
        # GlossaryExpander: real (no mock needed)
        glossary = GlossaryExpander()

        # EmbeddingClient: mock
        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)

        # IntentClassifier: real (keyword tier, no Bedrock)
        classifier = IntentClassifier(bedrock=None)

        # HybridSearcher: mock OpenSearch
        mock_os = MagicMock()
        mock_os.search_by_entity_name = AsyncMock(return_value=[
            _mock_os_hit("FUND_Product#3", "FUND_Product", "미래에셋인디아인프라",
                          doc_id="doc3", master_node_id="FUND_Product#3"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_os_hit("FUND_Fee#3_001", "FUND_Fee", "총보수",
                          doc_id="doc3", master_node_id="FUND_Product#3"),
        ])
        searcher = HybridSearcher(mock_os)

        # EntryResolver: real
        resolver = EntryResolver()

        # ── Phase 2 Setup (FundAgent with mock Neptune) ──
        mock_neptune_fund = MagicMock()
        mock_neptune_fund.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#3", "FUND_Product", {"name": "미래에셋인디아인프라"}),
            _mock_neptune_response("FUND_Fee#3_001", "FUND_Fee", {"fee_type": "총보수", "rate": "1.2%"}),
        ])
        fund_agent = FundAgent(neptune=mock_neptune_fund)
        corp_agent = CorpAgent(neptune=MagicMock())
        macro_agent = MacroAgent(neptune=MagicMock())

        # ── Orchestrator ──
        orch = Orchestrator(
            glossary=glossary, classifier=classifier,
            searcher=searcher, resolver=resolver,
            embedding=mock_embedding,
            fund_agent=fund_agent, corp_agent=corp_agent, macro_agent=macro_agent,
        )

        result = await orch.run("미래에셋인디아인프라 수수료 알려줘")

        # 검증
        assert isinstance(result, OrchestratorResult)
        assert "fund" in result.agents_used
        assert len(result.subgraph.nodes) >= 1
        assert any(n.node_id == "FUND_Product#3" for n in result.subgraph.nodes)
        assert len(result.stage_events) >= 4  # security, glossary, embedding, intent, search, resolve


class TestCrossDomainE2E:
    """Integration 6-2: CROSS_FUND_MACRO → MacroAgent → RelayContext → FundAgent → 병합 결과."""

    @pytest.mark.asyncio
    async def test_cross_fund_macro_e2e_pipeline(self):
        # Phase 1 mocks
        glossary = GlossaryExpander()
        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)
        classifier = IntentClassifier(bedrock=None)

        # HybridSearcher mock — 크로스 도메인 질의
        mock_os = MagicMock()
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_os_hit("MACRO_Indicator#금리", "MACRO_Indicator", "기준금리",
                          master_node_id="MACRO_Indicator#금리"),
            _mock_os_hit("FUND_Product#1", "FUND_Product", "KB성장",
                          master_node_id="FUND_Product#1"),
        ])
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[
            _mock_os_hit("MACRO_Trend#1", "MACRO_Trend", "금리 인상",
                          master_node_id="MACRO_Indicator#금리"),
        ])
        searcher = HybridSearcher(mock_os)
        resolver = EntryResolver()

        # Neptune mocks
        mock_neptune_macro = MagicMock()
        mock_neptune_macro.execute = AsyncMock(return_value=[
            _mock_neptune_response("MACRO_Indicator#금리", "MACRO_Indicator"),
            _mock_neptune_response("MACRO_Trend#1", "MACRO_Trend", {"direction": "up"}),
        ])
        mock_neptune_fund = MagicMock()
        mock_neptune_fund.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#1", "FUND_Product", {"name": "KB성장"}),
        ])

        macro_agent = MacroAgent(neptune=mock_neptune_macro)
        fund_agent = FundAgent(neptune=mock_neptune_fund)
        corp_agent = CorpAgent(neptune=MagicMock())

        orch = Orchestrator(
            glossary=glossary, classifier=classifier,
            searcher=searcher, resolver=resolver,
            embedding=mock_embedding,
            fund_agent=fund_agent, corp_agent=corp_agent, macro_agent=macro_agent,
        )

        result = await orch.run("금리 인상이 펀드 수익률에 미치는 영향")

        assert isinstance(result, OrchestratorResult)
        # 크로스 도메인 → 2개 에이전트 사용
        assert "macro" in result.agents_used
        assert "fund" in result.agents_used

        # 병합된 서브그래프에 양쪽 도메인 노드 모두 포함
        node_ids = [n.node_id for n in result.subgraph.nodes]
        assert any("MACRO_" in nid for nid in node_ids)
        assert any("FUND_" in nid for nid in node_ids)

        # FundAgent가 relay로 추가 쿼리를 실행했는지 (최소 2회)
        assert mock_neptune_fund.execute.await_count >= 2


class TestErrorScenarioE2E:
    """Integration 6-3: 에러 시나리오 — MacroAgent 에러 → 체인 중단, FundAgent 미실행."""

    @pytest.mark.asyncio
    async def test_macro_error_stops_chain(self):
        # Phase 1 mocks
        glossary = GlossaryExpander()
        mock_embedding = MagicMock()
        mock_embedding.embed = AsyncMock(return_value=[0.1] * 1024)
        classifier = IntentClassifier(bedrock=None)

        mock_os = MagicMock()
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_os_hit("MACRO_Indicator#금리", "MACRO_Indicator", "기준금리",
                          master_node_id="MACRO_Indicator#금리"),
        ])
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[])
        searcher = HybridSearcher(mock_os)
        resolver = EntryResolver()

        # MacroAgent: Neptune 에러
        mock_neptune_macro = MagicMock()
        mock_neptune_macro.execute = AsyncMock(side_effect=Exception("Neptune timeout"))
        macro_agent = MacroAgent(neptune=mock_neptune_macro)

        # FundAgent: 정상 (하지만 호출되면 안 됨)
        mock_neptune_fund = MagicMock()
        mock_neptune_fund.execute = AsyncMock(return_value=[
            _mock_neptune_response("FUND_Product#1", "FUND_Product"),
        ])
        fund_agent = FundAgent(neptune=mock_neptune_fund)
        corp_agent = CorpAgent(neptune=MagicMock())

        orch = Orchestrator(
            glossary=glossary, classifier=classifier,
            searcher=searcher, resolver=resolver,
            embedding=mock_embedding,
            fund_agent=fund_agent, corp_agent=corp_agent, macro_agent=macro_agent,
        )

        result = await orch.run("금리 인상이 펀드 수익률에 미치는 영향")

        # MacroAgent만 실행, FundAgent 미실행
        assert "macro" in result.agents_used
        assert "fund" not in result.agents_used

        # FundAgent Neptune은 호출되지 않음
        mock_neptune_fund.execute.assert_not_awaited()

        # 서브그래프 비어있음 (MacroAgent 에러로 결과 없음)
        assert len(result.subgraph.nodes) == 0
