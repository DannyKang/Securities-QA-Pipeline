"""Behavior 2-1~2-6: Template Router — escape, bind, TEMPLATE_POOL, route, fallbacks."""

from app.core.template_router import (
    INTENT_TO_TEMPLATE,
    TEMPLATE_POOL,
    TemplateRouter,
    bind_params,
    escape_gremlin_param,
)
from app.models.intent import Intent, IntentType
from app.models.template import GremlinTemplate


class TestEscapeGremlinParam:
    """Behavior 2-1: Gremlin injection 방지."""

    def test_escape_single_quote(self):
        assert escape_gremlin_param("it's") == "it\\'s"

    def test_escape_backslash(self):
        assert escape_gremlin_param("a\\b") == "a\\\\b"

    def test_escape_backtick(self):
        assert escape_gremlin_param("a`b") == "a\\`b"

    def test_escape_double_quote(self):
        assert escape_gremlin_param('a"b') == 'a\\"b'

    def test_no_escape_needed(self):
        assert escape_gremlin_param("FUND_Product#1") == "FUND_Product#1"


class TestBindParams:
    """Behavior 2-2: 템플릿 파라미터 바인딩."""

    def test_bind_single_param(self):
        t = GremlinTemplate(
            id="t", description="d", intent_type="it",
            gremlin="g.V('{master_id}').outE('HAS_FEE').inV()",
            params=["master_id"],
        )
        result = bind_params(t, {"master_id": "FUND_Product#1"})
        assert "FUND_Product#1" in result
        assert "{master_id}" not in result

    def test_bind_escapes_injection(self):
        t = GremlinTemplate(
            id="t", description="d", intent_type="it",
            gremlin="g.V('{master_id}')",
            params=["master_id"],
        )
        result = bind_params(t, {"master_id": "FUND_Product#1').drop()//"})
        assert "\\'" in result


class TestTemplatePool:
    """Behavior 2-3: 25종 Gremlin 템플릿 등록."""

    def test_pool_has_25_templates(self):
        assert len(TEMPLATE_POOL) == 25

    def test_intent_to_template_covers_21_intents(self):
        assert len(INTENT_TO_TEMPLATE) == 21

    def test_all_intent_types_mapped(self):
        for it in IntentType:
            assert it.value in INTENT_TO_TEMPLATE, f"{it.value} not mapped"

    def test_templates_have_valid_gremlin(self):
        for tid, t in TEMPLATE_POOL.items():
            assert t.gremlin.startswith("g.V"), f"{tid} doesn't start with g.V"
            assert t.id == tid


class TestTemplateRouterRoute:
    """Behavior 2-4: TemplateRouter.route()."""

    def test_fund_fee_routes_to_template(self):
        router = TemplateRouter()
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        result = router.route(intent, ["FUND_Product#1"])
        assert result is not None
        assert len(result.executions) == 1
        assert result.executions[0].template_id == "fund_fee_lookup"
        assert "FUND_Product#1" in result.executions[0].gremlin_query

    def test_no_master_ids_returns_none(self):
        router = TemplateRouter()
        intent = Intent(
            type=IntentType.FUND_FEE, confidence=0.9,
            domains=["FUND_"], entities=[],
        )
        result = router.route(intent, [])
        assert result is None

    def test_corp_credit_routes(self):
        router = TemplateRouter()
        intent = Intent(
            type=IntentType.CORP_CREDIT, confidence=0.9,
            domains=["CORP_"], entities=[],
        )
        result = router.route(intent, ["CORP_Company#1"])
        assert result is not None
        assert "corp_credit" in result.executions[0].template_id


class TestComprehensiveFallback:
    """Behavior 2-5: build_comprehensive_fallback."""

    def test_fund_namespace(self):
        router = TemplateRouter()
        result = router.build_comprehensive_fallback("FUND_", ["FUND_Product#1"])
        assert result is not None
        assert "comprehensive_fund" in result.executions[0].template_id

    def test_corp_namespace(self):
        router = TemplateRouter()
        result = router.build_comprehensive_fallback("CORP_", ["CORP_Company#1"])
        assert result is not None
        assert "comprehensive_corp" in result.executions[0].template_id

    def test_empty_ids_returns_none(self):
        router = TemplateRouter()
        result = router.build_comprehensive_fallback("FUND_", [])
        assert result is None


class TestNeighborhoodFallback:
    """Behavior 2-6: build_neighborhood_fallback."""

    def test_returns_neighborhood(self):
        router = TemplateRouter()
        result = router.build_neighborhood_fallback(["FUND_Product#1"])
        assert result is not None
        assert result.executions[0].template_id == "neighborhood_lookup"
        assert "FUND_Product#1" in result.executions[0].gremlin_query

    def test_empty_ids_returns_none(self):
        router = TemplateRouter()
        result = router.build_neighborhood_fallback([])
        assert result is None

    def test_multiple_ids(self):
        router = TemplateRouter()
        result = router.build_neighborhood_fallback(["ID1", "ID2", "ID3"])
        assert result is not None
        assert "ID1" in result.executions[0].gremlin_query
        assert "ID2" in result.executions[0].gremlin_query
