"""TDD tests for Unit 1 Backport — master_node_id denormalization.

Behavior 8-1: mapping (already verified in test_opensearch_extension.py)
Behavior 8-2: opensearch_indexer includes master_node_id in indexed doc
Behavior 8-3: entity_extractor assigns master_node_id via 4 rules
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.document import NodeRecord, EdgeRecord, ExtractionResult, DocumentType
from app.models.tbox import EdgeType, NodeType


# ── Helpers ──

def _node(node_id: str, node_type: NodeType, props: dict | None = None) -> NodeRecord:
    return NodeRecord(
        node_id=node_id,
        node_type=node_type,
        properties=props or {},
    )


def _edge(edge_type: EdgeType, source: str, target: str) -> EdgeRecord:
    return EdgeRecord(
        edge_id=f"e_{source}_{target}",
        edge_type=edge_type,
        source_node_id=source,
        target_node_id=target,
        properties={},
    )


# ── Behavior 8-1: mapping already verified in test_opensearch_extension.py ──

class TestMappingVerification:
    """Behavior 8-1: SECURITIES_INDEX_MAPPING has master_node_id (cross-check)."""

    def test_mapping_has_master_node_id_keyword(self):
        from app.clients.opensearch_client import SECURITIES_INDEX_MAPPING
        props = SECURITIES_INDEX_MAPPING["mappings"]["properties"]
        assert "master_node_id" in props
        assert props["master_node_id"]["type"] == "keyword"


# ── Behavior 8-2: OpenSearch Indexer includes master_node_id ──

class TestIndexerMasterNodeId:
    """Behavior 8-2: index_nodes() doc에 master_node_id 포함."""

    @pytest.mark.asyncio
    async def test_indexed_doc_contains_master_node_id(self):
        from app.pipeline.opensearch_indexer import OpenSearchIndexer

        mock_os = MagicMock()
        mock_os.ensure_index = AsyncMock()
        mock_os.bulk_index = AsyncMock(return_value={"errors": False, "items": [{}]})

        mock_embed = MagicMock()
        mock_embed.embed = AsyncMock(return_value=[0.1] * 1024)

        indexer = OpenSearchIndexer(mock_os, mock_embed)
        node = _node("FUND_Product#3", NodeType.FUND_PRODUCT, {
            "name": "미래에셋", "document_id": "doc1",
            "master_node_id": "FUND_Product#3",
        })

        await indexer.index_nodes([node])

        # Check bulk_index was called and doc has master_node_id
        call_args = mock_os.bulk_index.call_args
        docs = call_args[0][1]  # second positional arg = documents list
        assert len(docs) == 1
        assert "master_node_id" in docs[0]
        assert docs[0]["master_node_id"] == "FUND_Product#3"

    @pytest.mark.asyncio
    async def test_indexed_doc_master_node_id_empty_when_not_set(self):
        from app.pipeline.opensearch_indexer import OpenSearchIndexer

        mock_os = MagicMock()
        mock_os.ensure_index = AsyncMock()
        mock_os.bulk_index = AsyncMock(return_value={"errors": False, "items": [{}]})

        mock_embed = MagicMock()
        mock_embed.embed = AsyncMock(return_value=[0.1] * 1024)

        indexer = OpenSearchIndexer(mock_os, mock_embed)
        node = _node("FUND_Product#3", NodeType.FUND_PRODUCT, {
            "name": "미래에셋", "document_id": "doc1",
        })

        await indexer.index_nodes([node])

        call_args = mock_os.bulk_index.call_args
        docs = call_args[0][1]
        assert docs[0].get("master_node_id", "") == ""


# ── Behavior 8-3: Entity Extractor — master_node_id 할당 규칙 4가지 ──

class TestAssignMasterNodeId:
    """Behavior 8-3: _assign_master_node_id() 4 rules."""

    def test_rule1_master_node_self_reference(self):
        """Rule 1: Master 노드(FUND_Product, CORP_Company, MACRO_Indicator) → 자기참조."""
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("FUND_Product#3", NodeType.FUND_PRODUCT, {"name": "미래에셋"}),
            _node("CORP_Company#1", NodeType.CORP_COMPANY, {"name": "대한항공"}),
            _node("MACRO_Indicator#5", NodeType.MACRO_INDICATOR, {"indicator_name": "기준금리"}),
        ]
        edges = []

        EntityExtractor._assign_master_node_ids(nodes, edges)

        assert nodes[0].properties["master_node_id"] == "FUND_Product#3"
        assert nodes[1].properties["master_node_id"] == "CORP_Company#1"
        assert nodes[2].properties["master_node_id"] == "MACRO_Indicator#5"

    def test_rule2_child_node_parent_master(self):
        """Rule 2: Child 노드 → 부모 Master ID.
        FUND_Product → HAS_CLASS → FUND_Class → HAS_FEE → FUND_Fee
        Fee의 master는 FUND_Product.
        """
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("FUND_Product#3", NodeType.FUND_PRODUCT, {"name": "미래에셋"}),
            _node("FUND_Class#3_A", NodeType.FUND_CLASS, {"class_name": "A클래스"}),
            _node("FUND_Fee#3_A_001", NodeType.FUND_FEE, {"fee_type": "총보수"}),
        ]
        edges = [
            _edge(EdgeType.HAS_CLASS, "FUND_Product#3", "FUND_Class#3_A"),
            _edge(EdgeType.HAS_FEE, "FUND_Class#3_A", "FUND_Fee#3_A_001"),
        ]

        EntityExtractor._assign_master_node_ids(nodes, edges)

        assert nodes[0].properties["master_node_id"] == "FUND_Product#3"  # Master: self
        assert nodes[1].properties["master_node_id"] == "FUND_Product#3"  # Class → Product
        assert nodes[2].properties["master_node_id"] == "FUND_Product#3"  # Fee → Class → Product

    def test_rule2_corp_child_resolves_to_company(self):
        """Rule 2: CORP Child → CORP_Company master."""
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("CORP_Company#1", NodeType.CORP_COMPANY, {"name": "대한항공"}),
            _node("CORP_CreditRating#1_001", NodeType.CORP_CREDIT_RATING, {"grade": "AA+"}),
            _node("CORP_FinancialMetric#1_001", NodeType.CORP_FINANCIAL_METRIC, {"metric_name": "매출"}),
        ]
        edges = [
            _edge(EdgeType.HAS_RATING, "CORP_Company#1", "CORP_CreditRating#1_001"),
            _edge(EdgeType.HAS_METRIC, "CORP_Company#1", "CORP_FinancialMetric#1_001"),
        ]

        EntityExtractor._assign_master_node_ids(nodes, edges)

        assert nodes[1].properties["master_node_id"] == "CORP_Company#1"
        assert nodes[2].properties["master_node_id"] == "CORP_Company#1"

    def test_rule3_cross_domain_node_source_master(self):
        """Rule 3: Cross-domain 노드 → 원천 도메인 Master ID.
        MACRO_RatingChange is in MACRO domain but mentions a company.
        Its master should be within its own domain (MACRO_Indicator) via edge chain.
        """
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("MACRO_Indicator#5", NodeType.MACRO_INDICATOR, {"indicator_name": "기준금리"}),
            _node("MACRO_WeeklyReport#W1", NodeType.MACRO_WEEKLY_REPORT, {"report_title": "주간리뷰"}),
            _node("MACRO_RatingChange#W1_001", NodeType.MACRO_RATING_CHANGE,
                  {"company_name": "대한항공", "change_type": "upgrade"}),
        ]
        edges = [
            _edge(EdgeType.PUBLISHED_IN, "MACRO_Indicator#5", "MACRO_WeeklyReport#W1"),
            _edge(EdgeType.CONTAINS_RATING_CHANGE, "MACRO_WeeklyReport#W1", "MACRO_RatingChange#W1_001"),
        ]

        EntityExtractor._assign_master_node_ids(nodes, edges)

        # WeeklyReport → parent is MACRO_Indicator (master)
        assert nodes[1].properties["master_node_id"] == "MACRO_Indicator#5"
        # RatingChange → WeeklyReport → MACRO_Indicator (master)
        assert nodes[2].properties["master_node_id"] == "MACRO_Indicator#5"

    def test_rule4_orphan_node_empty_master(self):
        """Rule 4: 부모 없는 노드 (Document-like) → empty string."""
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("MACRO_Event#E1", NodeType.MACRO_EVENT, {"event_name": "금통위"}),
        ]
        edges = []  # No parent edges

        EntityExtractor._assign_master_node_ids(nodes, edges)

        assert nodes[0].properties["master_node_id"] == ""

    def test_multiple_domains_mixed(self):
        """Mixed nodes across domains all resolve correctly."""
        from app.pipeline.entity_extractor import EntityExtractor

        nodes = [
            _node("FUND_Product#3", NodeType.FUND_PRODUCT, {"name": "미래에셋"}),
            _node("FUND_Risk#3_001", NodeType.FUND_RISK, {"grade": "2등급"}),
            _node("CORP_Company#1", NodeType.CORP_COMPANY, {"name": "대한항공"}),
            _node("CORP_Industry#I1", NodeType.CORP_INDUSTRY, {"industry_name": "항공"}),
        ]
        edges = [
            _edge(EdgeType.HAS_RISK, "FUND_Product#3", "FUND_Risk#3_001"),
            _edge(EdgeType.BELONGS_TO, "CORP_Company#1", "CORP_Industry#I1"),
        ]

        EntityExtractor._assign_master_node_ids(nodes, edges)

        assert nodes[0].properties["master_node_id"] == "FUND_Product#3"
        assert nodes[1].properties["master_node_id"] == "FUND_Product#3"
        assert nodes[2].properties["master_node_id"] == "CORP_Company#1"
        assert nodes[3].properties["master_node_id"] == "CORP_Company#1"
