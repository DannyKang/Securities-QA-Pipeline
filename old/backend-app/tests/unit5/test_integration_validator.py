"""Integration 6-1 ~ 6-3: Self-Healing Validator E2E 통합 테스트."""

import json
from unittest.mock import AsyncMock

import pytest

from app.core.answer_generator import AnswerGenerator
from app.core.hallucination_validator import HallucinationValidator
from app.core.subgraph_pruner import SubgraphPruner
from app.models.intent import Intent, IntentType
from app.models.response import OrchestratorResult
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode
from app.models.validation import HallucinationResult


def _make_node(nid: str, ntype: str, props: dict | None = None) -> SubgraphNode:
    return SubgraphNode(node_id=nid, node_type=ntype, properties=props or {})


def _make_edge(eid: str, src: str, tgt: str, etype: str) -> SubgraphEdge:
    return SubgraphEdge(edge_id=eid, edge_type=etype, source_node_id=src, target_node_id=tgt)


# 공통 서브그래프: Product → Class → Fee
FUND_NODES = [
    _make_node("FUND_Product#1", "FUND_Product", {"name": "테스트펀드"}),
    _make_node("FUND_Class#1", "FUND_Class", {"class_name": "A클래스"}),
    _make_node("FUND_Fee#1", "FUND_Fee", {"fee_type": "총보수", "rate": "0.5%"}),
]
FUND_EDGES = [
    _make_edge("e1", "FUND_Product#1", "FUND_Class#1", "HAS_CLASS"),
    _make_edge("e2", "FUND_Class#1", "FUND_Fee#1", "HAS_FEE"),
]
FUND_SUBGRAPH = Subgraph(nodes=FUND_NODES, edges=FUND_EDGES)
FUND_INTENT = Intent(type=IntentType.FUND_FEE, confidence=0.95, domains=["FUND_"], entities=[])


class TestTemplateHighConfidenceE2E:
    """Integration 6-1: Template 경로 전체 E2E (High Confidence)."""

    @pytest.mark.asyncio
    async def test_template_path_high_confidence(self):
        """FUND_FEE Template → Prune → Answer+Citation → Validate → high confidence."""
        # Product→Class 인접 노드만 참조 → topo=1.0
        citations = json.dumps({
            "citations": [
                {"claim": "테스트펀드의 A클래스입니다.", "node_id": "FUND_Product#1", "property": "name", "value": "테스트펀드"},
                {"claim": "A클래스 정보입니다.", "node_id": "FUND_Class#1", "property": "class_name", "value": "A클래스"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {"content": [{"text": (
            "테스트펀드의 A클래스입니다. <<CITE:FUND_Product#1:name:테스트펀드>> "
            "A클래스 정보입니다. <<CITE:FUND_Class#1:class_name:A클래스>>\n"
            f"```json\n{citations}\n```"
        )}]}

        # S7: Prune (3 nodes < 80 → skip)
        pruner = SubgraphPruner()
        pruned = pruner.prune(FUND_SUBGRAPH, entry_node_ids=["FUND_Product#1"])
        assert len(pruned.nodes) == 3  # No pruning

        # S8: Answer + Citation
        gen = AnswerGenerator(bedrock=mock_bedrock)
        answer, sources, claims = await gen.generate("수수료 알려줘", pruned, FUND_INTENT)

        # S9: Validate
        val = HallucinationValidator()
        hal_result = await val.validate(answer, pruned, "template", claims)

        # 검증: high confidence (penalty=0, coverage=1.0, topo=1.0)
        assert hal_result.final_score >= 0.90
        assert hal_result.confidence_label == "high"
        assert hal_result.passed is True
        assert hal_result.source_penalty == 0.0
        assert hal_result.source_coverage == 1.0  # 2/2 verified
        mock_bedrock.invoke_with_retry.assert_called_once()


class TestDynamicUnvalidatedE2E:
    """Integration 6-2: Dynamic Unvalidated 경로 E2E (Low Confidence)."""

    @pytest.mark.asyncio
    async def test_dynamic_unvalidated_low_confidence(self):
        """dynamic_unvalidated → penalty=0.30 → final_score<0.90, passed=False."""
        # 일부만 verified인 claims
        citations = json.dumps({
            "citations": [
                {"claim": "테스트펀드 총보수", "node_id": "FUND_Fee#1", "property": "rate", "value": "0.5%"},
                {"claim": "없는 정보", "node_id": "NONEXISTENT#1", "property": "x", "value": "y"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {"content": [{"text": (
            f"답변 <<CITE:FUND_Fee#1:rate:0.5%>>\n```json\n{citations}\n```"
        )}]}

        pruner = SubgraphPruner()
        pruned = pruner.prune(FUND_SUBGRAPH)

        gen = AnswerGenerator(bedrock=mock_bedrock)
        answer, sources, claims = await gen.generate("질문", pruned, FUND_INTENT)

        val = HallucinationValidator()
        hal_result = await val.validate(answer, pruned, "dynamic_unvalidated", claims)

        # penalty=0.30, coverage=1/2=0.5
        assert hal_result.source_penalty == 0.30
        assert hal_result.source_coverage == 0.5
        assert hal_result.final_score < 0.90
        assert hal_result.passed is False


class TestBFSPruningTopoE2E:
    """Integration 6-3: BFS Pruning + Topo Faithfulness E2E."""

    @pytest.mark.asyncio
    async def test_bfs_pruning_connectivity_topo(self):
        """100노드 서브그래프 → BFS 80노드 → 연결성 유지 → Topo 통과."""
        # 100노드 체인 그래프
        nodes = [_make_node(f"N{i}", "FUND_Generic", {"val": str(i)}) for i in range(100)]
        nodes[0] = _make_node("N0", "FUND_Product", {"name": "메인"})  # 마스터 노드
        edges = [_make_edge(f"e{i}", f"N{i}", f"N{i+1}", "CONNECTS") for i in range(99)]
        big_sg = Subgraph(nodes=nodes, edges=edges)

        # S7: Prune
        pruner = SubgraphPruner()
        pruned = pruner.prune(big_sg, entry_node_ids=["N0"])
        assert len(pruned.nodes) == 80

        # 연결성 검증 — BFS로 모든 노드 도달 가능
        kept_ids = {n.node_id for n in pruned.nodes}
        adj: dict[str, set[str]] = {}
        for e in pruned.edges:
            adj.setdefault(e.source_node_id, set()).add(e.target_node_id)
            adj.setdefault(e.target_node_id, set()).add(e.source_node_id)
        visited: set[str] = set()
        queue = [pruned.nodes[0].node_id]
        visited.add(queue[0])
        while queue:
            curr = queue.pop(0)
            for nb in adj.get(curr, set()):
                if nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        assert visited == kept_ids, "프루닝 후 그래프 단절"

        # S8: Answer (pruned 내의 노드만 참조)
        # N0, N1 참조하는 citations
        citations = json.dumps({
            "citations": [
                {"claim": "메인 노드", "node_id": "N0", "property": "name", "value": "메인"},
                {"claim": "인접 노드", "node_id": "N1", "property": "val", "value": "1"},
            ]
        })
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke_with_retry.return_value = {"content": [{"text": (
            f"메인 노드 <<CITE:N0:name:메인>> 인접 <<CITE:N1:val:1>>\n"
            f"```json\n{citations}\n```"
        )}]}
        gen = AnswerGenerator(bedrock=mock_bedrock)
        answer, sources, claims = await gen.generate("정보", pruned, FUND_INTENT)

        # S9: Validate
        val = HallucinationValidator()
        hal_result = await val.validate(answer, pruned, "template", claims)

        # N0-N1 연결됨 → topo=1.0
        assert hal_result.topo_faithfulness == 1.0
        assert hal_result.passed is True
