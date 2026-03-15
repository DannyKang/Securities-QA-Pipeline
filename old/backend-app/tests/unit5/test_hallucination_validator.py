"""Behavior 4-1 ~ 4-5: HallucinationValidator 테스트."""

import pytest

from app.core.hallucination_validator import HallucinationValidator
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode
from app.models.validation import HallucinationResult, VerifiedClaim


def _make_node(nid: str, ntype: str = "FUND_Generic") -> SubgraphNode:
    return SubgraphNode(node_id=nid, node_type=ntype)


def _make_edge(eid: str, src: str, tgt: str, etype: str = "RELATES") -> SubgraphEdge:
    return SubgraphEdge(edge_id=eid, edge_type=etype, source_node_id=src, target_node_id=tgt)


class TestSourcePenalty:
    """Behavior 4-1: Layer 1 — Source Penalty."""

    @pytest.mark.asyncio
    async def test_template_zero_penalty(self):
        """query_source='template' → penalty=0.0."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "template", [])
        assert result.source_penalty == 0.0

    @pytest.mark.asyncio
    async def test_dynamic_unvalidated_high_penalty(self):
        """query_source='dynamic_unvalidated' → penalty=0.30."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "dynamic_unvalidated", [])
        assert result.source_penalty == 0.30

    @pytest.mark.asyncio
    async def test_comprehensive_fallback_penalty(self):
        """query_source='comprehensive_fallback' → penalty=0.05."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "comprehensive_fallback", [])
        assert result.source_penalty == 0.05

    @pytest.mark.asyncio
    async def test_neighborhood_fallback_penalty(self):
        """query_source='neighborhood_fallback' → penalty=0.10."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "neighborhood_fallback", [])
        assert result.source_penalty == 0.10

    @pytest.mark.asyncio
    async def test_unknown_source_default_penalty(self):
        """알 수 없는 query_source → penalty=0.30 (최대)."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "unknown_source", [])
        assert result.source_penalty == 0.30


class TestClaimCoverage:
    """Behavior 4-2: Layer 2 — Claim Coverage."""

    @pytest.mark.asyncio
    async def test_coverage_3_verified_1_unverified(self):
        """verified 3 + unverified 1 → coverage=0.75."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C")],
            edges=[],
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
            VerifiedClaim(claim_text="c3", source_node_id="C", verified=True),
            VerifiedClaim(claim_text="c4", source_node_id=None, verified=False),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.source_coverage == 0.75

    @pytest.mark.asyncio
    async def test_empty_claims_coverage_1(self):
        """claims 비어있으면 coverage=1.0."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "template", [])
        assert result.source_coverage == 1.0

    @pytest.mark.asyncio
    async def test_all_verified_coverage_1(self):
        """모두 verified → coverage=1.0."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[_make_node("A")], edges=[])
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="A", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.source_coverage == 1.0


class TestTopoFaithfulness:
    """Behavior 4-3: Layer 3 — Connected Components 기반 Topo Faithfulness."""

    @pytest.mark.asyncio
    async def test_partial_connectivity(self):
        """A-B 연결, B-C 연결, A-C 미연결 → connected=2, total=3, topo≈0.67."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C")],
            edges=[
                _make_edge("e1", "A", "B"),
                _make_edge("e2", "B", "C"),
            ],
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
            VerifiedClaim(claim_text="c3", source_node_id="C", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.connected_pairs == 2
        assert result.total_pairs == 3
        assert abs(result.topo_faithfulness - 2 / 3) < 0.01

    @pytest.mark.asyncio
    async def test_single_source_node_topo_1(self):
        """근거 노드 1개 이하 → topo=1.0."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[_make_node("A")], edges=[])
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.topo_faithfulness == 1.0
        assert result.connected_pairs == 0
        assert result.total_pairs == 0

    @pytest.mark.asyncio
    async def test_all_connected_topo_1(self):
        """근거 노드 3개 모두 연결 → topo=1.0."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C")],
            edges=[
                _make_edge("e1", "A", "B"),
                _make_edge("e2", "B", "C"),
                _make_edge("e3", "A", "C"),
            ],
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
            VerifiedClaim(claim_text="c3", source_node_id="C", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.topo_faithfulness == 1.0
        assert result.connected_pairs == 3

    @pytest.mark.asyncio
    async def test_disconnected_clusters_topo_zero(self):
        """TDD피드백 #2: 완전 단절 클러스터 → connected=0, topo=0.0, passed=False."""
        val = HallucinationValidator()
        # 클러스터1: A-B, 클러스터2: C-D (서로 연결 없음)
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C"), _make_node("D")],
            edges=[
                _make_edge("e1", "A", "B"),
                _make_edge("e2", "C", "D"),
            ],
        )
        # 클러스터1의 A + 클러스터2의 C를 동시 참조
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="C", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        assert result.connected_pairs == 0
        assert result.total_pairs == 1
        assert result.topo_faithfulness == 0.0

    @pytest.mark.asyncio
    async def test_disconnected_clusters_fail_overall(self):
        """TDD피드백 #2: 단절 그래프 topo=0 → final_score < 0.90, passed=False."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C"), _make_node("D")],
            edges=[_make_edge("e1", "A", "B"), _make_edge("e2", "C", "D")],
        )
        # A(클러스터1) + C(클러스터2): topo=0.0
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="C", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)
        # final = (1-0)×0.3 + 1.0×0.3 + 0.0×0.4 = 0.6
        assert result.final_score < 0.90
        assert result.passed is False


class TestFinalScore:
    """Behavior 4-4: Final Score 계산 + passed/confidence_label."""

    @pytest.mark.asyncio
    async def test_perfect_score(self):
        """(1-0.0)×0.3 + 1.0×0.3 + 1.0×0.4 = 1.0 → passed=True, 'high'."""
        val = HallucinationValidator()
        sg = Subgraph(nodes=[], edges=[])
        result = await val.validate("답변", sg, "template", [])
        # penalty=0, coverage=1.0 (empty), topo=1.0 (no pairs)
        assert result.final_score == 1.0
        assert result.passed is True
        assert result.confidence_label == "high"

    @pytest.mark.asyncio
    async def test_low_score(self):
        """(1-0.3)×0.3 + 0.5×0.3 + 0.5×0.4 = 0.56 → passed=False, 'low'."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B")],
            edges=[_make_edge("e1", "A", "B")],
        )
        # 2 verified + 2 unverified = coverage 0.5
        # 2 source nodes, 1 pair, A-B connected → topo=1.0... not 0.5
        # 대신 A, C (C not connected to A) 사용
        sg2 = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C")],
            edges=[_make_edge("e1", "A", "B")],  # A-B only
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="C", verified=True),
            VerifiedClaim(claim_text="c3", verified=False),
            VerifiedClaim(claim_text="c4", verified=False),
        ]
        result = await val.validate("답변", sg2, "dynamic_unvalidated", claims)
        # penalty=0.3, coverage=2/4=0.5, topo: A,C not connected → 0/1=0.0
        # final = (1-0.3)*0.3 + 0.5*0.3 + 0.0*0.4 = 0.21 + 0.15 + 0.0 = 0.36
        assert result.final_score < 0.90
        assert result.passed is False
        assert result.confidence_label == "low"

    @pytest.mark.asyncio
    async def test_medium_confidence(self):
        """0.85 <= final_score < 0.95 → 'medium'."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B")],
            edges=[_make_edge("e1", "A", "B")],
        )
        # penalty=0.05 (comprehensive), all verified, 2 nodes connected
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
        ]
        result = await val.validate("답변", sg, "comprehensive_fallback", claims)
        # penalty=0.05, coverage=1.0, topo=1.0
        # final = (1-0.05)*0.3 + 1.0*0.3 + 1.0*0.4 = 0.285 + 0.3 + 0.4 = 0.985
        # Actually 0.985 >= 0.95 → "high"
        # Let's use neighborhood_fallback: penalty=0.10
        result2 = await val.validate("답변", sg, "neighborhood_fallback", claims)
        # final = (1-0.10)*0.3 + 1.0*0.3 + 1.0*0.4 = 0.27 + 0.3 + 0.4 = 0.97
        # Still >= 0.95 → "high"
        # Need: 3 claims, 2 verified, 1 unverified → coverage=0.67
        claims_mixed = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
            VerifiedClaim(claim_text="c3", verified=False),
        ]
        result3 = await val.validate("답변", sg, "template", claims_mixed)
        # penalty=0.0, coverage=2/3≈0.667, topo=1.0 (A-B connected)
        # final = 1.0*0.3 + 0.667*0.3 + 1.0*0.4 = 0.3 + 0.2 + 0.4 = 0.9
        assert 0.85 <= result3.final_score < 0.95
        assert result3.confidence_label == "medium"


class TestValidateIntegration:
    """Behavior 4-5: validate() 통합 — 3-Layer 순서 실행."""

    @pytest.mark.asyncio
    async def test_validate_returns_hallucination_result(self):
        """validate() → HallucinationResult 반환."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B")],
            edges=[_make_edge("e1", "A", "B")],
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
        ]
        result = await val.validate("답변", sg, "template", claims)

        assert isinstance(result, HallucinationResult)
        assert result.query_source == "template"
        assert result.source_penalty == 0.0
        assert result.source_coverage == 1.0
        assert result.topo_faithfulness == 1.0
        assert result.final_score > 0
        assert result.confidence_label in ("high", "medium", "low")

    @pytest.mark.asyncio
    async def test_validate_all_fields_populated(self):
        """모든 필드가 채워짐."""
        val = HallucinationValidator()
        sg = Subgraph(
            nodes=[_make_node("A"), _make_node("B"), _make_node("C")],
            edges=[_make_edge("e1", "A", "B"), _make_edge("e2", "B", "C")],
        )
        claims = [
            VerifiedClaim(claim_text="c1", source_node_id="A", verified=True),
            VerifiedClaim(claim_text="c2", source_node_id="B", verified=True),
            VerifiedClaim(claim_text="c3", verified=False),
        ]
        result = await val.validate("답변", sg, "dynamic_validated", claims)

        assert result.query_source == "dynamic_validated"
        assert result.source_penalty == 0.05
        assert len(result.verified_claims) == 2
        assert len(result.unverified_claims) == 1
        assert 0 <= result.source_coverage <= 1.0
        assert 0 <= result.topo_faithfulness <= 1.0
        assert result.connected_pairs >= 0
        assert result.total_pairs >= 0
        assert 0 <= result.final_score <= 1.0
        assert isinstance(result.passed, bool)
