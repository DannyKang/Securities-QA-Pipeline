"""Behavior 1-1~1-2: Template Models — GremlinTemplate, TemplateExecution, ChainResult, ViolationType, SchemaViolation, ValidationResult."""

from app.models.template import (
    ChainResult,
    GremlinTemplate,
    SchemaViolation,
    TemplateExecution,
    ValidationResult,
    ViolationType,
)


class TestGremlinTemplate:
    def test_create_with_required_fields(self):
        t = GremlinTemplate(
            id="fund_fee_lookup",
            description="펀드 보수 조회",
            intent_type="fund_fee",
            gremlin="g.V('{master_id}').outE('HAS_FEE').inV()",
            params=["master_id"],
        )
        assert t.id == "fund_fee_lookup"
        assert t.intent_type == "fund_fee"
        assert "master_id" in t.params

    def test_defaults(self):
        t = GremlinTemplate(
            id="t1", description="d", intent_type="it",
            gremlin="g.V()", params=[],
        )
        assert t.max_depth == 2
        assert t.complexity == "simple"
        assert t.target_node_types == []

    def test_with_all_fields(self):
        t = GremlinTemplate(
            id="t1", description="d", intent_type="it",
            gremlin="g.V()", params=["p1"],
            max_depth=3, complexity="complex",
            target_node_types=["FUND_Product", "FUND_Fee"],
        )
        assert t.max_depth == 3
        assert t.complexity == "complex"
        assert len(t.target_node_types) == 2


class TestTemplateExecution:
    def test_create(self):
        ex = TemplateExecution(
            template_id="fund_fee_lookup",
            gremlin_query="g.V('FUND_Product#1').outE('HAS_FEE').inV()",
        )
        assert ex.template_id == "fund_fee_lookup"
        assert "FUND_Product#1" in ex.gremlin_query

    def test_defaults(self):
        ex = TemplateExecution(template_id="t", gremlin_query="g.V()")
        assert ex.params == {}
        assert ex.max_depth == 2
        assert ex.entry_node_ids == []


class TestChainResult:
    def test_create(self):
        ex = TemplateExecution(template_id="t1", gremlin_query="g.V()")
        cr = ChainResult(executions=[ex], chain_order=["t1"])
        assert len(cr.executions) == 1
        assert cr.chain_order == ["t1"]


class TestViolationType:
    def test_five_types(self):
        assert len(ViolationType) == 5
        assert ViolationType.INVALID_NODE_LABEL.value == "invalid_node_label"
        assert ViolationType.INVALID_EDGE_DIRECTION.value == "invalid_edge_direction"
        assert ViolationType.NAMESPACE_VIOLATION.value == "namespace_violation"
        assert ViolationType.INVALID_NODE_ID_FORMAT.value == "invalid_node_id_format"
        assert ViolationType.INVALID_STEP_FORMAT.value == "invalid_step_format"


class TestSchemaViolation:
    def test_create(self):
        v = SchemaViolation(
            violation_type=ViolationType.INVALID_NODE_LABEL,
            detail="'INVALID_Type' is not a valid node label",
            suggestion="Use one of: FUND_Product, FUND_Fee, ...",
        )
        assert v.violation_type == ViolationType.INVALID_NODE_LABEL
        assert "INVALID_Type" in v.detail


class TestValidationResult:
    def test_valid_result(self):
        r = ValidationResult(valid=True, validated_query="g.V()")
        assert r.valid is True
        assert r.violations == []
        assert r.validated_query == "g.V()"

    def test_invalid_result(self):
        v = SchemaViolation(
            violation_type=ViolationType.NAMESPACE_VIOLATION,
            detail="CORP_ label used by FUND_ agent",
            suggestion="Remove CORP_ labels",
        )
        r = ValidationResult(valid=False, violations=[v])
        assert r.valid is False
        assert len(r.violations) == 1
        assert r.validated_query == ""
