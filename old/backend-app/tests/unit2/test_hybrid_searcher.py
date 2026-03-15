"""TDD tests for core/hybrid_searcher.py — Branch A/B/C + BM25 keywords."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.intent import Entity, EntityType, Intent, IntentType
from app.models.query import ExpandedQuery, SearchBranch


def _mock_hit(node_id, node_type, node_label, doc_id="doc1", master_node_id="", score=1.0):
    return {
        "node_id": node_id, "node_type": node_type, "node_label": node_label,
        "score": score, "text_content": f"{node_type}: {node_label}",
        "document_id": doc_id, "master_node_id": master_node_id,
    }


class TestBranchDecision:
    """Behavior 6-1: Branch 분기 로직."""

    @pytest.mark.asyncio
    async def test_entity_triggers_branch_a(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_by_entity_name = AsyncMock(return_value=[
            _mock_hit("FUND_Product#3", "FUND_Product", "미래에셋인디아인프라", master_node_id="FUND_Product#3"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9, domains=["FUND_"],
            entities=[Entity(name="미래에셋인디아인프라", type=EntityType.FUND_NAME,
                             value="미래에셋인디아인프라")],
        )
        result = await hs.search("미래에셋인디아인프라 수수료", [0.1] * 1024, intent)
        assert result.branch == SearchBranch.A

    @pytest.mark.asyncio
    async def test_topic_intent_triggers_branch_b(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[
            _mock_hit("n1", "CORP_CreditRating", "AA+"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("n2", "CORP_Company", "대한항공"),
        ])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.CORP_CREDIT, confidence=0.9, domains=["CORP_"],
            entities=[],
        )
        result = await hs.search("신용등급 변경된 기업", [0.1] * 1024, intent)
        assert result.branch == SearchBranch.B

    @pytest.mark.asyncio
    async def test_no_entity_no_topic_triggers_branch_c(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("n1", "FUND_Product", "test"),
        ])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.FUND_OVERVIEW, confidence=0.5, domains=["FUND_"],
            entities=[],
        )
        result = await hs.search("이 펀드 괜찮아?", [0.1] * 1024, intent)
        assert result.branch == SearchBranch.C


class TestBranchA:
    """Behavior 6-2: Entity 무조건 포함 + filtered k-NN."""

    @pytest.mark.asyncio
    async def test_resolved_entity_at_front(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_by_entity_name = AsyncMock(return_value=[
            _mock_hit("FUND_Product#3", "FUND_Product", "미래에셋인디아인프라",
                       doc_id="doc3", master_node_id="FUND_Product#3"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("FUND_Fee#3_001", "FUND_Fee", "총보수", doc_id="doc3"),
        ])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9, domains=["FUND_"],
            entities=[Entity(name="미래에셋인디아인프라", type=EntityType.FUND_NAME,
                             value="미래에셋인디아인프라")],
        )
        result = await hs.search("수수료", [0.1] * 1024, intent)
        # Entity node must be first
        assert result.entry_nodes[0].node_id == "FUND_Product#3"


class TestBranchB:
    """Behavior 6-3: asyncio.gather 병렬 + RRF."""

    @pytest.mark.asyncio
    async def test_bm25_and_knn_both_called(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_text_with_synonyms = AsyncMock(return_value=[
            _mock_hit("n1", "CORP_CreditRating", "AA+"),
        ])
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("n2", "CORP_Company", "대한항공"),
        ])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.CORP_CREDIT, confidence=0.9, domains=["CORP_"],
            entities=[],
        )
        expanded = ExpandedQuery(
            original="신용등급", expanded="신용등급", synonyms_applied=[],
            embedding_text="신용등급", bm25_synonyms=["신용평가"],
        )
        result = await hs.search("신용등급", [0.1] * 1024, intent, expanded)

        mock_os.search_text_with_synonyms.assert_awaited_once()
        mock_os.search_knn.assert_awaited_once()
        assert result.branch == SearchBranch.B


class TestBranchC:
    """Behavior 6-4: pure k-NN."""

    @pytest.mark.asyncio
    async def test_pure_knn_results(self):
        from app.core.hybrid_searcher import HybridSearcher

        mock_os = MagicMock()
        mock_os.search_knn = AsyncMock(return_value=[
            _mock_hit("n1", "FUND_Product", "test", score=0.95),
            _mock_hit("n2", "FUND_Fee", "수수료", score=0.80),
        ])

        hs = HybridSearcher(mock_os)
        intent = Intent(
            type=IntentType.FUND_OVERVIEW, confidence=0.3, domains=["FUND_"],
            entities=[],
        )
        result = await hs.search("아무거나", [0.1] * 1024, intent)
        assert result.branch == SearchBranch.C
        assert len(result.entry_nodes) == 2


class TestBM25Keywords:
    """Behavior 6-5: 불용어 제거."""

    def test_stopwords_removed(self):
        from app.core.hybrid_searcher import _extract_bm25_keywords
        result = _extract_bm25_keywords("신용등급이 변경된 기업을 알려줘")
        assert "알려줘" not in result
        assert "신용등급이" in result or "신용등급" in result
        assert "기업을" in result or "기업" in result

    def test_short_words_removed(self):
        from app.core.hybrid_searcher import _extract_bm25_keywords
        result = _extract_bm25_keywords("이 수 것")
        # All 1-char words removed, fallback to original
        assert result == "이 수 것"

    def test_normal_keywords_preserved(self):
        from app.core.hybrid_searcher import _extract_bm25_keywords
        result = _extract_bm25_keywords("펀드 수익률 비교")
        assert "펀드" in result
        assert "수익률" in result
        assert "비교" in result
