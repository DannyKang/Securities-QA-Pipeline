"""Behavior 1-1 ~ 1-2: Validation Models 테스트."""

import pytest

from app.models.validation import HallucinationResult, VerifiedClaim


class TestVerifiedClaim:
    """Behavior 1-1: VerifiedClaim 모델 생성 및 defaults 검증."""

    def test_create_verified_claim_all_fields(self):
        """모든 필드를 지정하여 VerifiedClaim 생성."""
        claim = VerifiedClaim(
            claim_text="테스트펀드의 총보수는 0.5%입니다.",
            source_node_id="FUND_Fee#1",
            source_text="rate: 0.5%",
            verified=True,
        )
        assert claim.claim_text == "테스트펀드의 총보수는 0.5%입니다."
        assert claim.source_node_id == "FUND_Fee#1"
        assert claim.source_text == "rate: 0.5%"
        assert claim.verified is True

    def test_create_verified_claim_defaults(self):
        """source_node_id, source_text 없이 생성 시 None defaults."""
        claim = VerifiedClaim(claim_text="미검증 주장", verified=False)
        assert claim.source_node_id is None
        assert claim.source_text is None
        assert claim.verified is False

    def test_unverified_claim(self):
        """verified=False인 검증 실패 주장."""
        claim = VerifiedClaim(
            claim_text="존재하지 않는 정보",
            source_node_id=None,
            source_text=None,
            verified=False,
        )
        assert claim.verified is False
        assert claim.source_node_id is None


class TestHallucinationResult:
    """Behavior 1-2: HallucinationResult 모델 생성 및 confidence_label 분기 검증."""

    def test_create_high_confidence_result(self):
        """final_score >= 0.95 → confidence_label='high'."""
        result = HallucinationResult(
            query_source="template",
            source_penalty=0.0,
            verified_claims=[],
            unverified_claims=[],
            source_coverage=1.0,
            topo_faithfulness=1.0,
            connected_pairs=0,
            total_pairs=0,
            final_score=1.0,
            passed=True,
            confidence_label="high",
        )
        assert result.confidence_label == "high"
        assert result.passed is True
        assert result.final_score == 1.0

    def test_create_medium_confidence_result(self):
        """0.85 <= final_score < 0.95 → confidence_label='medium'."""
        result = HallucinationResult(
            query_source="comprehensive_fallback",
            source_penalty=0.05,
            verified_claims=[],
            unverified_claims=["미검증1"],
            source_coverage=0.9,
            topo_faithfulness=0.9,
            connected_pairs=1,
            total_pairs=1,
            final_score=0.90,
            passed=True,
            confidence_label="medium",
        )
        assert result.confidence_label == "medium"
        assert result.passed is True

    def test_create_low_confidence_result(self):
        """final_score < 0.85 → confidence_label='low'."""
        result = HallucinationResult(
            query_source="dynamic_unvalidated",
            source_penalty=0.30,
            verified_claims=[],
            unverified_claims=["미검증1", "미검증2"],
            source_coverage=0.5,
            topo_faithfulness=0.5,
            connected_pairs=0,
            total_pairs=1,
            final_score=0.56,
            passed=False,
            confidence_label="low",
        )
        assert result.confidence_label == "low"
        assert result.passed is False

    def test_all_fields_populated(self):
        """모든 필드가 올바르게 채워지는지 검증."""
        v_claim = VerifiedClaim(
            claim_text="검증된 주장",
            source_node_id="FUND_Product#1",
            source_text="name: 테스트펀드",
            verified=True,
        )
        result = HallucinationResult(
            query_source="template",
            source_penalty=0.0,
            verified_claims=[v_claim],
            unverified_claims=["미검증"],
            source_coverage=0.5,
            topo_faithfulness=0.8,
            connected_pairs=2,
            total_pairs=3,
            final_score=0.72,
            passed=False,
            confidence_label="low",
        )
        assert len(result.verified_claims) == 1
        assert len(result.unverified_claims) == 1
        assert result.connected_pairs == 2
        assert result.total_pairs == 3

    def test_default_empty_lists(self):
        """verified_claims, unverified_claims 기본값은 빈 리스트."""
        result = HallucinationResult(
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
        assert result.verified_claims == []
        assert result.unverified_claims == []
