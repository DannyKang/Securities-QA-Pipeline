"""Integration 7-1~7-3: Text-to-Query Engine E2E 통합 테스트."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.fund_agent import FundAgent
from app.core.query_generator import QueryGenerator
from app.core.schema_validator import SchemaValidator
from app.core.template_router import TemplateRouter
from app.core.traversal_engine import TraversalEngine, TraversalResult
from app.models.agent import AgentTask, AgentType
from app.models.intent import Intent, IntentType
from app.models.traversal import SubgraphEdge, SubgraphNode


# 다층 Neptune Mock 데이터
MOCK_FUND_FEE_PATH = [
    [
        {"T.id": "FUND_Product#1", "T.label": "FUND_Product", "name": "테스트펀드"},
        {"T.id": "e1", "T.label": "HAS_CLASS", "IN": {"T.id": "FUND_Class#1"}, "OUT": {"T.id": "FUND_Product#1"}},
        {"T.id": "FUND_Class#1", "T.label": "FUND_Class", "class_name": "A클래스"},
        {"T.id": "e2", "T.label": "HAS_FEE", "IN": {"T.id": "FUND_Fee#1"}, "OUT": {"T.id": "FUND_Class#1"}},
        {"T.id": "FUND_Fee#1", "T.label": "FUND_Fee", "fee_type": "총보수", "rate": "0.5%"},
    ],
]


class TestTemplatePathE2E:
    """Integration 7-1: Template 경로 E2E (단일 도메인)."""

    @pytest.mark.asyncio
    async def test_fund_fee_template_to_result(self):
        """FUND_FEE Intent + master_node_id → TemplateRouter → TraversalEngine → AgentResult."""
        mock_neptune = AsyncMock()
        mock_neptune.execute.return_value = MOCK_FUND_FEE_PATH

        router = TemplateRouter()
        engine = TraversalEngine(neptune=mock_neptune)

        agent = FundAgent(
            neptune=mock_neptune,
            router=router,
            engine=engine,
        )

        task = AgentTask(
            agent_type=AgentType.FUND,
            intent=Intent(
                type=IntentType.FUND_FEE, confidence=0.95,
                domains=["FUND_"], entities=[],
            ),
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )

        result = await agent.process_request(task)

        assert result.query_source == "template"
        assert len(result.subgraph.nodes) >= 3  # Product, Class, Fee
        node_types = {n.node_type for n in result.subgraph.nodes}
        assert "FUND_Product" in node_types
        assert "FUND_Fee" in node_types
        mock_neptune.execute.assert_called_once()
        # 쿼리에 FUND_Product#1이 포함되어야 함
        called_query = mock_neptune.execute.call_args[0][0]
        assert "FUND_Product#1" in called_query


class TestDynamicSelfHealingE2E:
    """Integration 7-2: Dynamic 경로 E2E (Self-Healing 1회 성공)."""

    @pytest.mark.asyncio
    async def test_dynamic_healing_success(self):
        """매핑 없는 상황 → QueryGenerator → SchemaValidator FAIL → 재생성 → PASS → TraversalEngine."""
        mock_neptune = AsyncMock()
        mock_neptune.execute.return_value = MOCK_FUND_FEE_PATH

        mock_bedrock = AsyncMock()
        # 1차: 축약형 out() → 위반
        # 2차: 올바른 outE().inV()
        mock_bedrock.invoke.side_effect = [
            "g.V('FUND_Product#1').out('HAS_CLASS')",
            "g.V('FUND_Product#1').outE('HAS_CLASS').inV().path().by(elementMap())",
        ]

        router = MagicMock()
        router.route.return_value = None  # 템플릿 매핑 없음
        router.build_comprehensive_fallback.return_value = None

        engine = TraversalEngine(neptune=mock_neptune)
        validator = SchemaValidator()
        generator = QueryGenerator(bedrock=mock_bedrock)

        agent = FundAgent(
            neptune=mock_neptune,
            router=router,
            engine=engine,
            generator=generator,
            validator=validator,
        )

        task = AgentTask(
            agent_type=AgentType.FUND,
            intent=Intent(
                type=IntentType.FUND_FEE, confidence=0.9,
                domains=["FUND_"], entities=[],
            ),
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )

        result = await agent.process_request(task)

        assert result.query_source == "dynamic_validated"
        assert mock_bedrock.invoke.call_count == 2  # 1차 실패 + 2차 성공
        assert len(result.subgraph.nodes) >= 1


class TestFullFallbackCascadeE2E:
    """Integration 7-3: 전체 Fallback Cascade E2E."""

    @pytest.mark.asyncio
    async def test_full_cascade_to_neighborhood(self):
        """Template 빈 → Comprehensive 빈 → Dynamic 빈 → Neighborhood 실행."""
        mock_neptune = AsyncMock()
        # 처음 3번 빈 결과, 4번째(neighborhood)에서 결과 반환
        empty_response = []
        neighborhood_response = [
            [
                {"T.id": "FUND_Product#1", "T.label": "FUND_Product", "name": "테스트"},
                {"T.id": "e1", "T.label": "HAS_CLASS", "IN": {"T.id": "FUND_Class#1"}, "OUT": {"T.id": "FUND_Product#1"}},
                {"T.id": "FUND_Class#1", "T.label": "FUND_Class", "class_name": "A클래스"},
            ],
        ]
        mock_neptune.execute.side_effect = [
            empty_response,  # template
            empty_response,  # comprehensive
            empty_response,  # dynamic
            neighborhood_response,  # neighborhood
        ]

        mock_bedrock = AsyncMock()
        mock_bedrock.invoke.return_value = (
            "g.V('FUND_Product#1').outE('HAS_CLASS').inV().path().by(elementMap())"
        )

        router = TemplateRouter()
        engine = TraversalEngine(neptune=mock_neptune)
        validator = SchemaValidator()
        generator = QueryGenerator(bedrock=mock_bedrock)

        agent = FundAgent(
            neptune=mock_neptune,
            router=router,
            engine=engine,
            generator=generator,
            validator=validator,
        )

        task = AgentTask(
            agent_type=AgentType.FUND,
            intent=Intent(
                type=IntentType.FUND_FEE, confidence=0.9,
                domains=["FUND_"], entities=[],
            ),
            entry_node_ids=["FUND_Product#1"],
            master_node_ids=["FUND_Product#1"],
        )

        result = await agent.process_request(task)

        assert result.query_source == "neighborhood_fallback"
        assert len(result.subgraph.nodes) >= 1
        assert mock_neptune.execute.call_count == 4  # template + comp + dynamic + neighborhood
