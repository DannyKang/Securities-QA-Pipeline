"""Behavior 6-1~6-4: Agent 통합 — Fallback Cascade."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.fund_agent import FundAgent
from app.core.traversal_engine import TraversalResult
from app.models.agent import AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType
from app.models.template import ChainResult, TemplateExecution
from app.models.traversal import Subgraph, SubgraphNode


def _make_task(intent_type=IntentType.FUND_FEE, master_ids=None):
    return AgentTask(
        agent_type=AgentType.FUND,
        intent=Intent(
            type=intent_type, confidence=0.9,
            domains=["FUND_"], entities=[],
        ),
        entry_node_ids=master_ids or ["FUND_Product#1"],
        master_node_ids=master_ids or ["FUND_Product#1"],
    )


def _traversal_with_nodes():
    """TraversalResult with nodes."""
    return TraversalResult(
        nodes=[SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product")],
        edges=[],
    )


def _traversal_empty():
    """TraversalResult empty."""
    return TraversalResult(nodes=[], edges=[])


class TestTemplateRouterPriority:
    """Behavior 6-1: Domain Agent가 Template Router를 우선 사용."""

    @pytest.mark.asyncio
    async def test_template_route_success(self):
        mock_neptune = AsyncMock()
        mock_router = MagicMock()
        mock_engine = AsyncMock()

        chain = ChainResult(
            executions=[TemplateExecution(
                template_id="fund_fee_lookup",
                gremlin_query="g.V('FUND_Product#1').outE('HAS_CLASS').inV()",
            )],
            chain_order=["fund_fee_lookup"],
        )
        mock_router.route.return_value = chain
        mock_engine.traverse.return_value = _traversal_with_nodes()

        agent = FundAgent(
            neptune=mock_neptune,
            router=mock_router,
            engine=mock_engine,
        )
        task = _make_task()
        result = await agent.process_request(task)

        assert result.query_source == "template"
        mock_router.route.assert_called_once()
        mock_engine.traverse.assert_called_once()


class TestComprehensiveFallback:
    """Behavior 6-2: Template 빈 결과 → Comprehensive Fallback."""

    @pytest.mark.asyncio
    async def test_comprehensive_fallback_used(self):
        mock_neptune = AsyncMock()
        mock_router = MagicMock()
        mock_engine = AsyncMock()

        # Template route returns chain but engine returns empty
        chain = ChainResult(
            executions=[TemplateExecution(
                template_id="fund_fee_lookup",
                gremlin_query="g.V('FUND_Product#1')",
            )],
            chain_order=["fund_fee_lookup"],
        )
        comp_chain = ChainResult(
            executions=[TemplateExecution(
                template_id="comprehensive_fund_lookup",
                gremlin_query="g.V('FUND_Product#1').union(...)",
            )],
            chain_order=["comprehensive_fund_lookup"],
        )
        mock_router.route.return_value = chain
        mock_router.build_comprehensive_fallback.return_value = comp_chain
        # 1st traverse (template) → empty, 2nd (comprehensive) → nodes
        mock_engine.traverse.side_effect = [_traversal_empty(), _traversal_with_nodes()]

        agent = FundAgent(
            neptune=mock_neptune,
            router=mock_router,
            engine=mock_engine,
        )
        task = _make_task()
        result = await agent.process_request(task)

        assert result.query_source == "comprehensive_fallback"


class TestDynamicGeneration:
    """Behavior 6-3: Dynamic Generation → Self-Healing → TraversalEngine."""

    @pytest.mark.asyncio
    async def test_dynamic_generation_used(self):
        mock_neptune = AsyncMock()
        mock_router = MagicMock()
        mock_engine = AsyncMock()
        mock_generator = AsyncMock()

        # Template: no mapping
        mock_router.route.return_value = None
        # Comprehensive: empty
        mock_router.build_comprehensive_fallback.return_value = None
        # Dynamic: generates valid query
        mock_generator.generate_with_healing.return_value = (
            "g.V('FUND_Product#1').outE('HAS_FEE').inV()",
            "dynamic_validated",
        )
        mock_engine.traverse.return_value = _traversal_with_nodes()

        agent = FundAgent(
            neptune=mock_neptune,
            router=mock_router,
            engine=mock_engine,
            generator=mock_generator,
        )
        task = _make_task()
        result = await agent.process_request(task)

        assert result.query_source == "dynamic_validated"
        mock_generator.generate_with_healing.assert_called_once()


class TestNeighborhoodFallback:
    """Behavior 6-4: 전체 Fallback 실패 → Neighborhood → 빈 Subgraph."""

    @pytest.mark.asyncio
    async def test_neighborhood_fallback_used(self):
        mock_neptune = AsyncMock()
        mock_router = MagicMock()
        mock_engine = AsyncMock()
        mock_generator = AsyncMock()

        # All prior steps fail
        mock_router.route.return_value = None
        mock_router.build_comprehensive_fallback.return_value = None
        mock_generator.generate_with_healing.return_value = ("g.V('BAD')", "dynamic_unvalidated")

        nb_chain = ChainResult(
            executions=[TemplateExecution(
                template_id="neighborhood_lookup",
                gremlin_query="g.V('FUND_Product#1').bothE().otherV()",
            )],
            chain_order=["neighborhood_lookup"],
        )
        mock_router.build_neighborhood_fallback.return_value = nb_chain

        # dynamic traverse → empty, neighborhood traverse → nodes
        mock_engine.traverse.side_effect = [_traversal_empty(), _traversal_with_nodes()]

        agent = FundAgent(
            neptune=mock_neptune,
            router=mock_router,
            engine=mock_engine,
            generator=mock_generator,
        )
        task = _make_task()
        result = await agent.process_request(task)

        assert result.query_source == "neighborhood_fallback"

    @pytest.mark.asyncio
    async def test_all_fallbacks_fail_returns_empty(self):
        mock_neptune = AsyncMock()
        mock_router = MagicMock()
        mock_engine = AsyncMock()
        mock_generator = AsyncMock()

        mock_router.route.return_value = None
        mock_router.build_comprehensive_fallback.return_value = None
        mock_generator.generate_with_healing.return_value = ("g.V('BAD')", "dynamic_unvalidated")
        mock_router.build_neighborhood_fallback.return_value = None
        mock_engine.traverse.return_value = _traversal_empty()

        agent = FundAgent(
            neptune=mock_neptune,
            router=mock_router,
            engine=mock_engine,
            generator=mock_generator,
        )
        task = _make_task()
        result = await agent.process_request(task)

        assert len(result.subgraph.nodes) == 0
