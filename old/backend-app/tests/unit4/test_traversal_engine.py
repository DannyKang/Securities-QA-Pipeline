"""Behavior 5-1~5-3: Traversal Engine — path 파싱, traverse, 중복 제거."""

from unittest.mock import AsyncMock

import pytest

from app.core.traversal_engine import TraversalEngine
from app.models.template import TemplateExecution


# Neptune path().by(elementMap()) 실제 응답 형태의 다층 Mock 데이터
MOCK_PATH_RESPONSE = [
    # 경로 1: Product → Class → Fee
    [
        {"T.id": "FUND_Product#1", "T.label": "FUND_Product", "name": "테스트펀드", "code": "F001"},
        {"T.id": "e1", "T.label": "HAS_CLASS", "IN": {"T.id": "FUND_Class#1"}, "OUT": {"T.id": "FUND_Product#1"}},
        {"T.id": "FUND_Class#1", "T.label": "FUND_Class", "class_name": "A클래스"},
        {"T.id": "e2", "T.label": "HAS_FEE", "IN": {"T.id": "FUND_Fee#1"}, "OUT": {"T.id": "FUND_Class#1"}},
        {"T.id": "FUND_Fee#1", "T.label": "FUND_Fee", "fee_type": "총보수", "rate": "0.5%"},
    ],
    # 경로 2: Product → Class → Fee (다른 수수료)
    [
        {"T.id": "FUND_Product#1", "T.label": "FUND_Product", "name": "테스트펀드", "code": "F001"},
        {"T.id": "e1", "T.label": "HAS_CLASS", "IN": {"T.id": "FUND_Class#1"}, "OUT": {"T.id": "FUND_Product#1"}},
        {"T.id": "FUND_Class#1", "T.label": "FUND_Class", "class_name": "A클래스"},
        {"T.id": "e3", "T.label": "HAS_FEE", "IN": {"T.id": "FUND_Fee#2"}, "OUT": {"T.id": "FUND_Class#1"}},
        {"T.id": "FUND_Fee#2", "T.label": "FUND_Fee", "fee_type": "판매보수", "rate": "0.3%"},
    ],
]


class TestParsePathResults:
    """Behavior 5-1: _parse_path_results — Neptune path() 응답 파싱."""

    def test_parses_nodes_and_edges(self):
        engine = TraversalEngine(neptune=AsyncMock())
        nodes, edges = engine._parse_path_results(MOCK_PATH_RESPONSE)
        # 3개 고유 노드: Product#1, Class#1, Fee#1, Fee#2
        node_ids = {n.node_id for n in nodes}
        assert "FUND_Product#1" in node_ids
        assert "FUND_Class#1" in node_ids
        assert "FUND_Fee#1" in node_ids
        assert "FUND_Fee#2" in node_ids

    def test_parses_edge_details(self):
        engine = TraversalEngine(neptune=AsyncMock())
        nodes, edges = engine._parse_path_results(MOCK_PATH_RESPONSE)
        edge_types = {e.edge_type for e in edges}
        assert "HAS_CLASS" in edge_types
        assert "HAS_FEE" in edge_types

    def test_node_properties_preserved(self):
        engine = TraversalEngine(neptune=AsyncMock())
        nodes, edges = engine._parse_path_results(MOCK_PATH_RESPONSE)
        product = next(n for n in nodes if n.node_id == "FUND_Product#1")
        assert product.node_type == "FUND_Product"
        assert product.properties.get("name") == "테스트펀드"

    def test_empty_response(self):
        engine = TraversalEngine(neptune=AsyncMock())
        nodes, edges = engine._parse_path_results([])
        assert nodes == []
        assert edges == []


class TestTraverse:
    """Behavior 5-2: traverse() — TemplateExecution 실행 + Subgraph 추출."""

    @pytest.mark.asyncio
    async def test_successful_traversal(self):
        mock_neptune = AsyncMock()
        mock_neptune.execute.return_value = MOCK_PATH_RESPONSE
        engine = TraversalEngine(neptune=mock_neptune)

        execution = TemplateExecution(
            template_id="fund_fee_lookup",
            gremlin_query="g.V('FUND_Product#1').outE('HAS_CLASS').inV().outE('HAS_FEE').inV().path().by(elementMap())",
        )
        result = await engine.traverse([execution])
        assert len(result.nodes) > 0
        assert len(result.edges) > 0
        mock_neptune.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_neptune_error_recorded(self):
        mock_neptune = AsyncMock()
        mock_neptune.execute.side_effect = Exception("Neptune connection timeout")
        engine = TraversalEngine(neptune=mock_neptune)

        execution = TemplateExecution(
            template_id="test",
            gremlin_query="g.V('ID#1')",
        )
        result = await engine.traverse([execution])
        assert len(result.nodes) == 0
        assert len(result.events) == 1
        assert "timeout" in result.events[0].detail


class TestDeduplication:
    """Behavior 5-3: 중복 노드 제거."""

    @pytest.mark.asyncio
    async def test_duplicate_nodes_deduped(self):
        """2개 execution에서 같은 node_id → 결과에 1건만."""
        mock_neptune = AsyncMock()
        # 두 execution이 같은 경로 결과를 반환
        mock_neptune.execute.return_value = MOCK_PATH_RESPONSE
        engine = TraversalEngine(neptune=mock_neptune)

        exec1 = TemplateExecution(template_id="t1", gremlin_query="g.V('FUND_Product#1')")
        exec2 = TemplateExecution(template_id="t2", gremlin_query="g.V('FUND_Product#1')")
        result = await engine.traverse([exec1, exec2])

        # FUND_Product#1이 2번 반환되었지만 결과에 1건만 있어야 함
        product_count = sum(1 for n in result.nodes if n.node_id == "FUND_Product#1")
        assert product_count == 1
