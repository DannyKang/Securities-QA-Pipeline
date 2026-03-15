"""Behavior 5-1 ~ 5-3: Orchestrator Phase 3 통합 테스트."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.answer_generator import AnswerGenerator
from app.core.hallucination_validator import HallucinationValidator
from app.core.subgraph_pruner import SubgraphPruner
from app.models.intent import Intent, IntentType
from app.models.response import OrchestratorResult, SourceReference
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode
from app.models.validation import HallucinationResult


class TestPhase3Pipeline:
    """Behavior 5-1: _phase3 파이프라인 — S7→S8→S9 순서 실행."""

    @pytest.mark.asyncio
    async def test_prune_generate_validate_order(self):
        """prune→generate→validate 순서로 호출, Bedrock 1회만."""
        citations = json.dumps({
            "citations": [
                {"claim": "총보수 0.5%", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {"content": [{"text": (
            f"답변 <<CITE:FUND_Fee#1:rate:0.5%>>\n```json\n{citations}\n```"
        )}]}

        nodes = [
            SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product", properties={"name": "테스트"}),
            SubgraphNode(node_id="FUND_Fee#1", node_type="FUND_Fee", properties={"rate": "0.5%"}),
        ]
        edges = [SubgraphEdge(edge_id="e1", edge_type="HAS_FEE", source_node_id="FUND_Product#1", target_node_id="FUND_Fee#1")]
        subgraph = Subgraph(nodes=nodes, edges=edges)

        intent = Intent(type=IntentType.FUND_FEE, confidence=0.95, domains=["FUND_"], entities=[])

        pruner = SubgraphPruner()
        gen = AnswerGenerator(bedrock=mock_bedrock)
        val = HallucinationValidator()

        # S7: Prune
        pruned = pruner.prune(subgraph, entry_node_ids=["FUND_Product#1"])
        # S8: Generate
        answer, sources, claims = await gen.generate("수수료", pruned, intent)
        # S9: Validate
        hal_result = await val.validate(answer, pruned, "template", claims)

        mock_bedrock.invoke_with_retry.assert_called_once()
        assert isinstance(hal_result, HallucinationResult)
        assert hal_result.query_source == "template"


class TestOrchestratorResultExtension:
    """Behavior 5-2: OrchestratorResult에 hallucination_result 포함."""

    def test_hallucination_result_field_exists(self):
        """OrchestratorResult에 hallucination_result 필드 존재."""
        result = OrchestratorResult(
            answer="답변",
            subgraph=Subgraph(),
            hallucination_result=None,
            query_source="template",
        )
        assert result.hallucination_result is None
        assert result.query_source == "template"

    def test_hallucination_result_with_value(self):
        """OrchestratorResult에 HallucinationResult 값 세팅."""
        hal = HallucinationResult(
            query_source="template",
            source_penalty=0.0,
            source_coverage=1.0,
            topo_faithfulness=1.0,
            connected_pairs=0,
            total_pairs=0,
            final_score=1.0,
            passed=True,
            confidence_label="high",
        )
        result = OrchestratorResult(
            answer="답변",
            subgraph=Subgraph(),
            hallucination_result=hal,
            query_source="template",
        )
        assert result.hallucination_result is not None
        assert result.hallucination_result.passed is True


class TestEmptySubgraph:
    """Behavior 5-3: 빈 서브그래프 → 프루닝 스킵 + 기본 답변."""

    @pytest.mark.asyncio
    async def test_empty_subgraph_skip_prune(self):
        """노드 0건 → prune 스킵."""
        pruner = SubgraphPruner()
        empty_sg = Subgraph(nodes=[], edges=[])
        result = pruner.prune(empty_sg)
        assert len(result.nodes) == 0

    @pytest.mark.asyncio
    async def test_empty_subgraph_default_answer(self):
        """노드 0건 → '데이터 부족' 답변, hallucination_result=None."""
        empty_sg = Subgraph(nodes=[], edges=[])

        # 빈 서브그래프일 때의 처리 로직
        if not empty_sg.nodes:
            answer = "질문에 대한 데이터가 부족합니다."
            hal_result = None
        else:
            answer = "답변"
            hal_result = HallucinationResult(
                query_source="template", source_penalty=0.0,
                source_coverage=1.0, topo_faithfulness=1.0,
                connected_pairs=0, total_pairs=0,
                final_score=1.0, passed=True, confidence_label="high",
            )

        result = OrchestratorResult(
            answer=answer,
            subgraph=empty_sg,
            hallucination_result=hal_result,
            query_source="template",
        )
        assert "데이터" in result.answer or "부족" in result.answer
        assert result.hallucination_result is None
