"""Integration 10-1: PHASE 1 전체 파이프라인 흐름 E2E 검증.

GlossaryExpander → IntentClassifier → HybridSearcher → EntryResolver
Branch A/B/C 각각 1건씩 시나리오 검증 (mock OpenSearch + Bedrock).
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.entry_resolver import EntryResolver
from app.core.glossary_expander import GlossaryExpander
from app.core.hybrid_searcher import HybridSearcher
from app.core.intent_classifier import IntentClassifier
from app.models.query import SearchBranch


def _mock_hit(node_id, node_type, node_label, doc_id="doc1", master_node_id="", score=1.0):
    return {
        "node_id": node_id, "node_type": node_type, "node_label": node_label,
        "score": score, "text_content": f"{node_type}: {node_label}",
        "document_id": doc_id, "master_node_id": master_node_id,
    }


class TestBranchAE2E:
    """E2E: 엔티티 포함 질의 → Branch A."""

    @pytest.mark.asyncio
    async def test_fund_entity_query_pipeline(self):
        query = "미래에셋인디아인프라 수수료 알려줘"

        # Step 1: GlossaryExpander
        expander = GlossaryExpander()
        expanded = expander.expand(query)
        assert expanded.original == query
        assert "수수료" in expanded.embedding_text

        # Step 2: IntentClassifier (no Bedrock — keyword-only)
        classifier = IntentClassifier(bedrock=None)
        intent = await classifier.classify(query)
        # Should detect FUND_FEE intent + fund entity
        assert len(intent.entities) >= 1
        fund_entities = [e for e in intent.entities if e.type.value == "fund_name"]
        assert len(fund_entities) >= 1
        assert "미래에셋" in fund_entities[0].value

        # Step 3: HybridSearcher (mock OpenSearch)
        mock_os = MagicMock()
        mock_os.search_by_entity_name = AsyncMock(return_value=[
            _mock_hit("FUND_Product#3", "FUND_Product", "미래에셋인디아인프라",
                       doc_id="doc3", master_node_id="FUND_Product#3"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("FUND_Fee#3_001", "FUND_Fee", "총보수",
                       doc_id="doc3", master_node_id="FUND_Product#3"),
        ])

        searcher = HybridSearcher(mock_os)
        search_result = await searcher.search(
            query, [0.1] * 1024, intent, expanded,
        )
        assert search_result.branch == SearchBranch.A
        assert search_result.entry_nodes[0].node_id == "FUND_Product#3"

        # Step 4: EntryResolver
        resolver = EntryResolver()
        resolved = resolver.resolve(search_result)
        assert "FUND_Product#3" in resolved.master_node_ids


class TestBranchBE2E:
    """E2E: 토픽 질의 (엔티티 없음) → Branch B (RRF)."""

    @pytest.mark.asyncio
    async def test_topic_query_pipeline(self):
        query = "신용등급 변경된 기업"

        # Step 1: GlossaryExpander
        expander = GlossaryExpander()
        expanded = expander.expand(query)
        assert expanded.original == query

        # Step 2: IntentClassifier
        classifier = IntentClassifier(bedrock=None)
        intent = await classifier.classify(query)
        assert intent.type.value == "corp_credit"
        assert len(intent.entities) == 0  # no entity in this query

        # Step 3: HybridSearcher (mock)
        mock_os = MagicMock()
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[
            _mock_hit("CORP_CreditRating#1_001", "CORP_CreditRating", "AA+",
                       master_node_id="CORP_Company#1"),
            _mock_hit("CORP_CreditChange#1_001", "CORP_CreditChange", "upgrade",
                       master_node_id="CORP_Company#1"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("CORP_Company#1", "CORP_Company", "대한항공",
                       master_node_id="CORP_Company#1"),
        ])

        searcher = HybridSearcher(mock_os)
        search_result = await searcher.search(
            query, [0.1] * 1024, intent, expanded,
        )
        assert search_result.branch == SearchBranch.B
        mock_os.search_text_with_synonyms.assert_awaited_once()
        mock_os.search_knn.assert_awaited_once()

        # Step 4: EntryResolver
        resolver = EntryResolver()
        resolved = resolver.resolve(search_result)
        assert "CORP_Company#1" in resolved.master_node_ids


class TestBranchCE2E:
    """E2E: 매칭 불가 질의 → Branch C (pure k-NN)."""

    @pytest.mark.asyncio
    async def test_fallback_query_pipeline(self):
        query = "이 펀드 괜찮아?"

        # Step 1: GlossaryExpander
        expander = GlossaryExpander()
        expanded = expander.expand(query)

        # Step 2: IntentClassifier — low confidence, no keywords match well
        classifier = IntentClassifier(bedrock=None)
        intent = await classifier.classify(query)
        # No entity, falls through to fallback intent
        assert len(intent.entities) == 0

        # Step 3: HybridSearcher (mock)
        mock_os = MagicMock()
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("FUND_Product#1", "FUND_Product", "KB성장유망주",
                       master_node_id="FUND_Product#1", score=0.92),
            _mock_hit("FUND_Product#2", "FUND_Product", "미래에셋가치",
                       master_node_id="FUND_Product#2", score=0.88),
        ])

        searcher = HybridSearcher(mock_os)
        search_result = await searcher.search(
            query, [0.1] * 1024, intent, expanded,
        )
        assert search_result.branch == SearchBranch.C
        assert len(search_result.entry_nodes) == 2

        # Step 4: EntryResolver
        resolver = EntryResolver()
        resolved = resolver.resolve(search_result)
        assert len(resolved.master_node_ids) == 2
        assert "FUND_Product#1" in resolved.master_node_ids
        assert "FUND_Product#2" in resolved.master_node_ids


class TestGlossaryToSearchIntegration:
    """GlossaryExpander의 bm25_synonyms가 HybridSearcher Branch B에 전달되는지 검증."""

    @pytest.mark.asyncio
    async def test_bm25_synonyms_passed_to_search(self):
        # "신용등급 변경" → CORP_CREDIT (in TOPIC_SEARCH_INTENTS) → Branch B
        # "신용등급" has synonyms in glossary
        query = "신용등급 변경된 기업"

        expander = GlossaryExpander()
        expanded = expander.expand(query)
        # 신용등급 → bm25_synonyms should include alternatives
        assert len(expanded.bm25_synonyms) > 0

        classifier = IntentClassifier(bedrock=None)
        intent = await classifier.classify(query)
        assert intent.type.value == "corp_credit"

        mock_os = MagicMock()
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[
            _mock_hit("n1", "CORP_CreditRating", "AA+", master_node_id="CORP_Company#1"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("n2", "CORP_Company", "대한항공", master_node_id="CORP_Company#1"),
        ])

        searcher = HybridSearcher(mock_os)
        result = await searcher.search(query, [0.1] * 1024, intent, expanded)

        assert result.branch == SearchBranch.B
        # bm25_synonyms should have been passed to search_text_with_synonyms
        call_args = mock_os.search_text_with_synonyms.call_args
        args, kwargs = call_args
        # synonyms is the 3rd positional arg (index_name, query, synonyms, ...)
        synonyms_arg = args[2] if len(args) > 2 else kwargs.get("synonyms", [])
        assert len(synonyms_arg) > 0
