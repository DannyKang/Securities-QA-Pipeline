"""Behavior 3-1~3-6: Schema Validator — 5종 규칙 검증 + validate() 통합."""

from app.core.schema_validator import SchemaValidator
from app.models.template import ViolationType


class TestCheckNodeLabels:
    """Behavior 3-1: R1 — Node Label 검증."""

    def test_valid_label_passes(self):
        v = SchemaValidator()
        violations = v._check_node_labels(
            "g.V('FUND_Product#1').outE('HAS_CLASS').inV().hasLabel('FUND_Class')"
        )
        assert len(violations) == 0

    def test_invalid_label_detected(self):
        v = SchemaValidator()
        violations = v._check_node_labels(
            "g.V().hasLabel('INVALID_Type')"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_NODE_LABEL
        assert "INVALID_Type" in violations[0].detail

    def test_multiple_labels_in_hasLabel(self):
        v = SchemaValidator()
        violations = v._check_node_labels(
            "g.V().hasLabel('FUND_Product', 'FUND_Class')"
        )
        assert len(violations) == 0

    def test_mixed_valid_invalid_labels(self):
        v = SchemaValidator()
        violations = v._check_node_labels(
            "g.V().hasLabel('FUND_Product', 'BAD_Label')"
        )
        assert len(violations) == 1
        assert "BAD_Label" in violations[0].detail


class TestCheckEdgeDirections:
    """Behavior 3-2: R2 — Edge Direction 검증 (bothE 허용)."""

    def test_correct_direction_passes(self):
        v = SchemaValidator()
        violations = v._check_edge_directions(
            "g.V('FUND_Class#1').outE('HAS_FEE').inV()"
        )
        assert len(violations) == 0

    def test_unknown_edge_type_detected(self):
        v = SchemaValidator()
        violations = v._check_edge_directions(
            "g.V().outE('FAKE_EDGE').inV()"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_EDGE_DIRECTION
        assert "FAKE_EDGE" in violations[0].detail

    def test_bothE_peer_of_passes(self):
        """피드백 반영: bothE('PEER_OF') 양방향 엣지는 허용."""
        v = SchemaValidator()
        violations = v._check_edge_directions(
            "g.V('CORP_Company#1').bothE('PEER_OF').otherV()"
        )
        assert len(violations) == 0

    def test_inE_correct_direction_passes(self):
        v = SchemaValidator()
        violations = v._check_edge_directions(
            "g.V('FUND_Fee#1').inE('HAS_FEE').outV()"
        )
        assert len(violations) == 0


class TestCheckNamespace:
    """Behavior 3-3: R3 — Namespace 격리 검증."""

    def test_same_namespace_passes(self):
        v = SchemaValidator()
        violations = v._check_namespace(
            "g.V().hasLabel('FUND_Product').outE('HAS_CLASS').inV()",
            "FUND_",
        )
        assert len(violations) == 0

    def test_cross_namespace_violation(self):
        v = SchemaValidator()
        violations = v._check_namespace(
            "g.V().hasLabel('CORP_Company')",
            "FUND_",
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.NAMESPACE_VIOLATION

    def test_multiple_namespace_violations(self):
        v = SchemaValidator()
        violations = v._check_namespace(
            "g.V().hasLabel('CORP_Company').outE().inV().hasLabel('MACRO_Indicator')",
            "FUND_",
        )
        assert len(violations) == 2


class TestCheckNodeIdFormat:
    """Behavior 3-4: R4 — Node ID Format 검증."""

    def test_valid_id_format(self):
        v = SchemaValidator()
        violations = v._check_node_id_format(
            "g.V('FUND_Product#1')"
        )
        assert len(violations) == 0

    def test_invalid_id_format(self):
        v = SchemaValidator()
        violations = v._check_node_id_format(
            "g.V('invalid_id')"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_NODE_ID_FORMAT
        assert "invalid_id" in violations[0].detail

    def test_multiple_valid_ids(self):
        v = SchemaValidator()
        violations = v._check_node_id_format(
            "g.V('FUND_Product#1', 'FUND_Product#2')"
        )
        assert len(violations) == 0


class TestCheckStepFormat:
    """Behavior 3-5: R5 — Step Format 검증 (피드백 #1)."""

    def test_explicit_step_passes(self):
        v = SchemaValidator()
        violations = v._check_step_format(
            "g.V().outE('HAS_FEE').inV().inE('HAS_CLASS').outV()"
        )
        assert len(violations) == 0

    def test_shorthand_out_detected(self):
        v = SchemaValidator()
        violations = v._check_step_format(
            "g.V().out('HAS_FEE')"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_STEP_FORMAT
        assert "out(" in violations[0].detail

    def test_shorthand_in_detected(self):
        v = SchemaValidator()
        violations = v._check_step_format(
            "g.V().in('HAS_CLASS')"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_STEP_FORMAT

    def test_shorthand_both_detected(self):
        v = SchemaValidator()
        violations = v._check_step_format(
            "g.V().both('PEER_OF')"
        )
        assert len(violations) == 1
        assert violations[0].violation_type == ViolationType.INVALID_STEP_FORMAT

    def test_bothE_not_flagged(self):
        v = SchemaValidator()
        violations = v._check_step_format(
            "g.V().bothE('PEER_OF').otherV()"
        )
        assert len(violations) == 0


class TestValidateIntegration:
    """Behavior 3-6: validate() 통합 — 5종 규칙 모두 실행."""

    def test_valid_query_passes(self):
        v = SchemaValidator()
        result = v.validate(
            "g.V('FUND_Product#1').outE('HAS_CLASS').inV().path().by(elementMap())",
            "FUND_",
        )
        assert result.valid is True
        assert len(result.violations) == 0
        assert result.validated_query != ""

    def test_multiple_violations_detected(self):
        v = SchemaValidator()
        result = v.validate(
            "g.V('bad_id').hasLabel('INVALID_Type').out('HAS_FEE')",
            "FUND_",
        )
        assert result.valid is False
        assert len(result.violations) >= 2
        assert result.validated_query == ""

    def test_namespace_violation_in_validate(self):
        v = SchemaValidator()
        result = v.validate(
            "g.V('CORP_Company#1').outE('HAS_RATING').inV()",
            "FUND_",
        )
        assert result.valid is False
        vt = [v.violation_type for v in result.violations]
        assert ViolationType.NAMESPACE_VIOLATION in vt
