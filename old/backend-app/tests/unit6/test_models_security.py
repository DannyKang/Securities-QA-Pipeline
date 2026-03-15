"""Unit 6 Security Models — TDD Tests."""

import pytest

from app.models.security import BlockedReason, SecurityCheckResult, Persona, RbacScope


# ── Behavior 1-1: BlockedReason + SecurityCheckResult ──


class TestBlockedReason:
    def test_enum_values(self):
        assert BlockedReason.GREMLIN_INJECTION == "gremlin_injection"
        assert BlockedReason.PROMPT_INJECTION == "prompt_injection"
        assert BlockedReason.INPUT_TOO_LONG == "input_too_long"
        assert BlockedReason.INVALID_INPUT == "invalid_input"

    def test_enum_count(self):
        assert len(BlockedReason) == 4


class TestSecurityCheckResult:
    def test_passed_default(self):
        result = SecurityCheckResult(passed=True)
        assert result.passed is True
        assert result.blocked_reason is None
        assert result.detail == ""

    def test_blocked_with_reason(self):
        result = SecurityCheckResult(
            passed=False,
            blocked_reason=BlockedReason.GREMLIN_INJECTION,
            detail="Gremlin injection detected",
        )
        assert result.passed is False
        assert result.blocked_reason == BlockedReason.GREMLIN_INJECTION
        assert result.detail == "Gremlin injection detected"


# ── Behavior 1-2: Persona + RbacScope ──


class TestPersona:
    def test_enum_values(self):
        assert Persona.ANALYST == "analyst"
        assert Persona.INVESTOR == "investor"
        assert Persona.COMPLIANCE == "compliance"
        assert Persona.PRESENTER == "presenter"

    def test_enum_count(self):
        assert len(Persona) == 4


class TestRbacScope:
    def test_defaults(self):
        scope = RbacScope(accessible_node_types=["FUND_Product"])
        assert scope.accessible_node_types == ["FUND_Product"]
        assert scope.accessible_domains == []
        assert scope.can_view_trace is False
        assert scope.can_view_sources is True

    def test_full_construction(self):
        scope = RbacScope(
            accessible_node_types=["FUND_Product", "CORP_Company"],
            accessible_domains=["FUND_", "CORP_"],
            can_view_trace=True,
            can_view_sources=True,
        )
        assert scope.accessible_domains == ["FUND_", "CORP_"]
        assert scope.can_view_trace is True

    def test_accessible_domains_field_exists(self):
        """피드백 #2: accessible_domains 필드 반드시 존재."""
        scope = RbacScope(
            accessible_node_types=[],
            accessible_domains=["FUND_", "MACRO_"],
        )
        assert "accessible_domains" in scope.model_fields
        assert scope.accessible_domains == ["FUND_", "MACRO_"]
