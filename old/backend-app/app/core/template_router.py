"""Template Router — 25종 Gremlin 템플릿 매핑 + 파라미터 바인딩."""

from app.models.intent import IntentType
from app.models.template import ChainResult, GremlinTemplate, TemplateExecution


def escape_gremlin_param(value: str) -> str:
    """Gremlin 파라미터 이스케이프 (injection 방지)."""
    return (
        value.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("`", "\\`")
        .replace('"', '\\"')
    )


def bind_params(template: GremlinTemplate, params: dict[str, str]) -> str:
    """템플릿 파라미터 바인딩 — 플레이스홀더 치환 + 이스케이프."""
    query = template.gremlin
    for key, value in params.items():
        safe_value = escape_gremlin_param(value)
        query = query.replace(f"'{{{key}}}'", f"'{safe_value}'")
    return query


# ── 25종 Gremlin 템플릿 ──

TEMPLATE_POOL: dict[str, GremlinTemplate] = {
    # ── FUND Domain (7) ──
    "fund_fee_lookup": GremlinTemplate(
        id="fund_fee_lookup",
        description="펀드 보수/수수료 + 총비용 조회",
        intent_type="fund_fee",
        gremlin=(
            "g.V('{master_id}').as('product').union("
            "outE('HAS_CLASS').inV().as('class').outE('HAS_FEE').inV().as('fee'),"
            "outE('HAS_CLASS').inV().outE('HAS_COST_PROJECTION').inV().as('cost')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="simple",
        target_node_types=["FUND_Product", "FUND_Class", "FUND_Fee", "FUND_CostProjection"],
    ),
    "fund_performance_lookup": GremlinTemplate(
        id="fund_performance_lookup",
        description="펀드 수익률/성과 + 벤치마크 + 변동성 조회",
        intent_type="fund_performance",
        gremlin=(
            "g.V('{master_id}').as('product').union("
            "outE('HAS_CLASS').inV().as('class').outE('HAS_PERFORMANCE').inV().as('perf'),"
            "outE('TRACKS_INDEX').inV().as('benchmark')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="simple",
        target_node_types=["FUND_Product", "FUND_Class", "FUND_Performance", "FUND_Benchmark"],
    ),
    "fund_holding_lookup": GremlinTemplate(
        id="fund_holding_lookup",
        description="펀드 보유종목 조회",
        intent_type="fund_holding",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('HAS_HOLDING').inV().as('holding')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["FUND_Product", "FUND_Holding"],
    ),
    "fund_risk_lookup": GremlinTemplate(
        id="fund_risk_lookup",
        description="펀드 위험등급 + 위험요인 + 환헤지 조회",
        intent_type="fund_risk",
        gremlin=(
            "g.V('{master_id}').as('product').union("
            "outE('HAS_RISK').inV().as('risk'),"
            "outE('HAS_RISK_FACTOR').inV().as('risk_factor'),"
            "outE('HAS_HEDGE_POLICY').inV().as('hedge')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["FUND_Product", "FUND_Risk", "FUND_RiskFactor", "FUND_HedgePolicy"],
    ),
    "fund_manager_lookup": GremlinTemplate(
        id="fund_manager_lookup",
        description="펀드 운용역 정보 조회",
        intent_type="fund_manager",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('MANAGED_BY').inV().as('manager')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["FUND_Product", "FUND_Manager"],
    ),
    "fund_overview_lookup": GremlinTemplate(
        id="fund_overview_lookup",
        description="펀드 종합 정보 조회",
        intent_type="fund_overview",
        gremlin=(
            "g.V('{master_id}').as('product').union("
            "outE('HAS_CLASS').inV().as('class'),"
            "outE('HAS_RISK').inV().as('risk'),"
            "outE('HAS_RISK_FACTOR').inV().as('risk_factor'),"
            "outE('TRACKS_INDEX').inV().as('benchmark'),"
            "outE('HAS_STRATEGY').inV().as('strategy'),"
            "outE('MANAGED_BY').inV().as('manager'),"
            "outE('HAS_CLASSIFICATION').inV().as('classification'),"
            "outE('HAS_HEDGE_POLICY').inV().as('hedge'),"
            "outE('BELONGS_TO_FAMILY').inV().as('family')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="complex",
        target_node_types=["FUND_Product"],
    ),
    "fund_comparison_lookup": GremlinTemplate(
        id="fund_comparison_lookup",
        description="펀드 비교 (단일 펀드 기준 정보 조회)",
        intent_type="fund_comparison",
        gremlin=(
            "g.V('{master_id}').as('product').union("
            "outE('HAS_CLASS').inV().outE('HAS_FEE').inV(),"
            "outE('HAS_CLASS').inV().outE('HAS_PERFORMANCE').inV(),"
            "outE('HAS_RISK').inV()"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="complex",
        target_node_types=[
            "FUND_Product", "FUND_Class", "FUND_Fee",
            "FUND_Performance", "FUND_Risk",
        ],
    ),
    # ── CORP Domain (5) ──
    "corp_financial_lookup": GremlinTemplate(
        id="corp_financial_lookup",
        description="기업 재무지표 + 운영지표 조회",
        intent_type="corp_financial",
        gremlin=(
            "g.V('{master_id}').as('company').union("
            "outE('HAS_METRIC').inV().as('metric'),"
            "outE('HAS_OPERATIONAL_METRIC').inV().as('ops'),"
            "outE('HAS_SUBSIDIARY').inV().as('sub')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["CORP_Company", "CORP_FinancialMetric", "CORP_OperationalMetric", "CORP_Subsidiary"],
    ),
    "corp_credit_lookup": GremlinTemplate(
        id="corp_credit_lookup",
        description="기업 신용등급/변동 + 매크로 등급변동 조회",
        intent_type="corp_credit",
        gremlin=(
            "g.V('{master_id}').as('company').union("
            "outE('HAS_RATING').inV().as('rating'),"
            "outE('HAS_CREDIT_CHANGE').inV().as('change'),"
            "outE('HAS_CREDIT_CHANGE').inV().inE('CORRESPONDS_TO').outV().as('macro_change'),"
            "outE('HAS_CREDIT_CHANGE').inV().inE('CORRESPONDS_TO').outV()"
            ".inE('CONTAINS_RATING_CHANGE').outV().as('report')"
            ".outE('CONTAINS_RATING_CHANGE').inV().as('all_changes')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=3,
        complexity="complex",
        target_node_types=["CORP_Company", "CORP_CreditRating", "CORP_CreditChange", "MACRO_RatingChange", "MACRO_WeeklyReport"],
    ),
    "corp_structure_lookup": GremlinTemplate(
        id="corp_structure_lookup",
        description="기업 자회사 + 운영자산 구조 조회",
        intent_type="corp_structure",
        gremlin=(
            "g.V('{master_id}').as('company').union("
            "outE('HAS_SUBSIDIARY').inV().as('subsidiary'),"
            "outE('HAS_OPERATIONAL_METRIC').inV().as('ops')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["CORP_Company", "CORP_Subsidiary", "CORP_OperationalMetric"],
    ),
    "corp_industry_lookup": GremlinTemplate(
        id="corp_industry_lookup",
        description="기업 산업분류 조회",
        intent_type="corp_industry",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('BELONGS_TO').inV().as('industry')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["CORP_Company", "CORP_Industry"],
    ),
    "corp_overview_lookup": GremlinTemplate(
        id="corp_overview_lookup",
        description="기업 종합 정보 조회",
        intent_type="corp_overview",
        gremlin=(
            "g.V('{master_id}').as('company').union("
            "outE('BELONGS_TO').inV().as('industry'),"
            "outE('HAS_RATING').inV().as('rating'),"
            "outE('HAS_METRIC').inV().as('metric'),"
            "outE('HAS_SUBSIDIARY').inV().as('subsidiary'),"
            "outE('HAS_CREDIT_CHANGE').inV().as('change'),"
            "outE('HAS_OPERATIONAL_METRIC').inV().as('ops')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="complex",
        target_node_types=["CORP_Company"],
    ),
    # ── MACRO Domain (5) ──
    "macro_rate_lookup": GremlinTemplate(
        id="macro_rate_lookup",
        description="금리/지표 추이 조회",
        intent_type="macro_rate",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('SHOWS_TREND').inV().as('trend')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["MACRO_Indicator", "MACRO_Trend"],
    ),
    "macro_event_lookup": GremlinTemplate(
        id="macro_event_lookup",
        description="매크로 이벤트 조회",
        intent_type="macro_event",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('TRIGGERS').inV().as('trend')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["MACRO_Event", "MACRO_Trend"],
    ),
    "macro_spread_lookup": GremlinTemplate(
        id="macro_spread_lookup",
        description="신용스프레드 조회",
        intent_type="macro_spread",
        gremlin=(
            "g.V('{master_id}')"
            ".outE('HAS_SPREAD').inV().as('spread')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=1,
        complexity="simple",
        target_node_types=["MACRO_Sector", "MACRO_CreditSpread"],
    ),
    "macro_trend_lookup": GremlinTemplate(
        id="macro_trend_lookup",
        description="매크로 트렌드 + 투자전략 조회 (bidirectional)",
        intent_type="macro_trend",
        gremlin=(
            "g.V('{master_id}').as('start').union("
            # Forward: Indicator → Trend, Report → Strategy
            "outE('SHOWS_TREND').inV().as('trend'),"
            "outE('PUBLISHED_IN').inV().as('report'),"
            "outE('PUBLISHED_IN').inV()"
            ".outE('RECOMMENDS_STRATEGY').inV().as('strategy'),"
            # Reverse: Strategy/Report → parent → siblings
            "inE('RECOMMENDS_STRATEGY').outV().as('parent_report'),"
            "inE('RECOMMENDS_STRATEGY').outV()"
            ".inE('PUBLISHED_IN').outV().as('parent_indicator'),"
            # Reverse: Trend → Indicator
            "inE('SHOWS_TREND').outV().as('parent_ind'),"
            # WeeklyReport forward traversals
            "outE('RECOMMENDS_STRATEGY').inV().as('wr_strategy'),"
            "outE('CONTAINS_RATING_CHANGE').inV().as('wr_change'),"
            "outE('HAS_INVESTOR_FLOW').inV().as('wr_flow')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="complex",
        target_node_types=["MACRO_Indicator", "MACRO_Trend", "MACRO_WeeklyReport", "MACRO_Strategy"],
    ),
    "macro_rating_status_lookup": GremlinTemplate(
        id="macro_rating_status_lookup",
        description="등급 변동 현황 전체 조회 (WeeklyReport or RatingChange 기준)",
        intent_type="macro_rating_status",
        gremlin=(
            "g.V('{master_id}').as('start').union("
            "identity(),"
            # Forward: WeeklyReport → children
            "outE('CONTAINS_RATING_CHANGE').inV().as('change'),"
            "outE('HAS_INVESTOR_FLOW').inV().as('flow'),"
            "inE('PUBLISHED_IN').outV().as('indicator'),"
            # Reverse: RatingChange → WeeklyReport → siblings
            "inE('CONTAINS_RATING_CHANGE').outV().as('report'),"
            "inE('CONTAINS_RATING_CHANGE').outV()"
            ".outE('CONTAINS_RATING_CHANGE').inV().as('sibling')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=2,
        complexity="complex",
        target_node_types=["MACRO_WeeklyReport", "MACRO_RatingChange", "MACRO_InvestorFlow", "MACRO_Indicator"],
    ),
    # ── Cross-Domain (3) ──
    "cross_fund_macro_lookup": GremlinTemplate(
        id="cross_fund_macro_lookup",
        description="펀드-매크로 연관 조회",
        intent_type="cross_fund_macro",
        gremlin=(
            "g.V('{master_id}').as('start').union("
            "outE('HAS_HOLDING').inV().outE('REFERS_TO').inV().as('corp'),"
            "outE('TRACKS_INDEX').inV().as('benchmark')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=3,
        complexity="complex",
        target_node_types=["FUND_Product", "FUND_Holding", "CORP_Company"],
    ),
    "cross_corp_macro_lookup": GremlinTemplate(
        id="cross_corp_macro_lookup",
        description="기업-매크로 연관 조회 (재무+등급+매크로 연결)",
        intent_type="cross_corp_macro",
        gremlin=(
            "g.V('{master_id}').as('company').union("
            "outE('BELONGS_TO').inV().as('industry'),"
            "outE('HAS_RATING').inV().as('rating'),"
            "outE('HAS_CREDIT_CHANGE').inV().as('change'),"
            "outE('HAS_METRIC').inV().as('metric'),"
            "outE('HAS_OPERATIONAL_METRIC').inV().as('ops'),"
            "outE('HAS_CREDIT_CHANGE').inV()"
            ".inE('CORRESPONDS_TO').outV().as('macro_change'),"
            "outE('HAS_CREDIT_CHANGE').inV()"
            ".inE('CORRESPONDS_TO').outV()"
            ".inE('CONTAINS_RATING_CHANGE').outV().as('report')"
            ").path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=3,
        complexity="complex",
        target_node_types=["CORP_Company", "CORP_Industry", "CORP_CreditRating",
                           "CORP_FinancialMetric", "CORP_OperationalMetric",
                           "MACRO_RatingChange", "MACRO_WeeklyReport"],
    ),
    "cross_fund_corp_lookup": GremlinTemplate(
        id="cross_fund_corp_lookup",
        description="펀드-기업 연관 조회",
        intent_type="cross_fund_corp",
        gremlin=(
            "g.V('{master_id}').as('product')"
            ".outE('HAS_HOLDING').inV().as('holding')"
            ".outE('REFERS_TO').inV().as('corp')"
            ".path().by(elementMap())"
        ),
        params=["master_id"],
        max_depth=3,
        complexity="complex",
        target_node_types=["FUND_Product", "FUND_Holding", "CORP_Company"],
    ),
    # ── Fallback 템플릿 (5) ──
    "neighborhood_lookup": GremlinTemplate(
        id="neighborhood_lookup",
        description="1-hop 이웃 탐색",
        intent_type="neighborhood",
        gremlin=(
            "g.V({master_ids})"
            ".bothE().otherV().dedup()"
            ".path().by(elementMap())"
        ),
        params=["master_ids"],
        max_depth=1,
        complexity="simple",
        target_node_types=[],
    ),
    "comprehensive_fund_lookup": GremlinTemplate(
        id="comprehensive_fund_lookup",
        description="FUND 전체 관계 탐색",
        intent_type="comprehensive_fund",
        gremlin=(
            "g.V({master_ids}).as('product').union("
            "outE('HAS_CLASS').inV().as('class'),"
            "outE('HAS_RISK').inV().as('risk'),"
            "outE('HAS_RISK_FACTOR').inV().as('risk_factor'),"
            "outE('TRACKS_INDEX').inV().as('benchmark'),"
            "outE('HAS_STRATEGY').inV().as('strategy'),"
            "outE('MANAGED_BY').inV().as('manager'),"
            "outE('HAS_CLASSIFICATION').inV().as('classification'),"
            "outE('HAS_HOLDING').inV().as('holding'),"
            "outE('HAS_HEDGE_POLICY').inV().as('hedge'),"
            "outE('BELONGS_TO_FAMILY').inV().as('family'),"
            "outE('HAS_CLASS').inV().outE('HAS_FEE').inV().as('fee'),"
            "outE('HAS_CLASS').inV().outE('HAS_PERFORMANCE').inV().as('perf'),"
            "outE('HAS_CLASS').inV().outE('HAS_COST_PROJECTION').inV().as('cost')"
            ").path().by(elementMap())"
        ),
        params=["master_ids"],
        max_depth=2,
        complexity="complex",
        target_node_types=["FUND_Product"],
    ),
    "comprehensive_corp_lookup": GremlinTemplate(
        id="comprehensive_corp_lookup",
        description="CORP 전체 관계 탐색",
        intent_type="comprehensive_corp",
        gremlin=(
            "g.V({master_ids}).as('company').union("
            "outE('BELONGS_TO').inV().as('industry'),"
            "outE('HAS_RATING').inV().as('rating'),"
            "outE('HAS_CREDIT_CHANGE').inV().as('change'),"
            "outE('HAS_METRIC').inV().as('metric'),"
            "outE('HAS_SUBSIDIARY').inV().as('subsidiary'),"
            "outE('HAS_OPERATIONAL_METRIC').inV().as('ops')"
            ").path().by(elementMap())"
        ),
        params=["master_ids"],
        max_depth=2,
        complexity="complex",
        target_node_types=["CORP_Company"],
    ),
    "comprehensive_macro_lookup": GremlinTemplate(
        id="comprehensive_macro_lookup",
        description="MACRO 전체 관계 탐색 (bidirectional)",
        intent_type="comprehensive_macro",
        gremlin=(
            "g.V({master_ids}).as('start').union("
            # Forward: Indicator → children
            "outE('SHOWS_TREND').inV().as('trend'),"
            "outE('PUBLISHED_IN').inV().as('report'),"
            "outE('PUBLISHED_IN').inV().outE('RECOMMENDS_STRATEGY').inV().as('strategy'),"
            "outE('PUBLISHED_IN').inV().outE('HAS_INVESTOR_FLOW').inV().as('flow'),"
            "outE('PUBLISHED_IN').inV().outE('CONTAINS_RATING_CHANGE').inV().as('change'),"
            # Reverse: RatingChange/InvestorFlow → WeeklyReport → siblings
            "inE('CONTAINS_RATING_CHANGE').outV().as('parent_report'),"
            "inE('CONTAINS_RATING_CHANGE').outV()"
            ".outE('CONTAINS_RATING_CHANGE').inV().as('sibling_change'),"
            # Reverse: WeeklyReport → all children
            "outE('CONTAINS_RATING_CHANGE').inV().as('wr_change'),"
            "outE('HAS_INVESTOR_FLOW').inV().as('wr_flow'),"
            "outE('RECOMMENDS_STRATEGY').inV().as('wr_strategy')"
            ").path().by(elementMap())"
        ),
        params=["master_ids"],
        max_depth=3,
        complexity="complex",
        target_node_types=["MACRO_Indicator", "MACRO_WeeklyReport", "MACRO_RatingChange"],
    ),
    "fund_comparison_multi": GremlinTemplate(
        id="fund_comparison_multi",
        description="다중 펀드 비교",
        intent_type="fund_comparison_multi",
        gremlin=(
            "g.V({master_ids}).as('product').union("
            "outE('HAS_CLASS').inV().outE('HAS_FEE').inV(),"
            "outE('HAS_CLASS').inV().outE('HAS_PERFORMANCE').inV(),"
            "outE('HAS_RISK').inV()"
            ").path().by(elementMap())"
        ),
        params=["master_ids"],
        max_depth=2,
        complexity="complex",
        target_node_types=[
            "FUND_Product", "FUND_Class", "FUND_Fee",
            "FUND_Performance", "FUND_Risk",
        ],
    ),
}


# ── Intent → Template 매핑 (20종) ──

INTENT_TO_TEMPLATE: dict[str, str] = {
    IntentType.FUND_FEE.value: "fund_fee_lookup",
    IntentType.FUND_PERFORMANCE.value: "fund_performance_lookup",
    IntentType.FUND_HOLDING.value: "fund_holding_lookup",
    IntentType.FUND_RISK.value: "fund_risk_lookup",
    IntentType.FUND_MANAGER.value: "fund_manager_lookup",
    IntentType.FUND_OVERVIEW.value: "fund_overview_lookup",
    IntentType.FUND_COMPARISON.value: "fund_comparison_lookup",
    IntentType.CORP_FINANCIAL.value: "corp_financial_lookup",
    IntentType.CORP_CREDIT.value: "corp_credit_lookup",
    IntentType.CORP_STRUCTURE.value: "corp_structure_lookup",
    IntentType.CORP_INDUSTRY.value: "corp_industry_lookup",
    IntentType.CORP_OVERVIEW.value: "corp_overview_lookup",
    IntentType.MACRO_RATE.value: "macro_rate_lookup",
    IntentType.MACRO_EVENT.value: "macro_event_lookup",
    IntentType.MACRO_SPREAD.value: "macro_spread_lookup",
    IntentType.MACRO_TREND.value: "macro_trend_lookup",
    IntentType.MACRO_RATING_STATUS.value: "macro_rating_status_lookup",
    IntentType.CROSS_FUND_MACRO.value: "cross_fund_macro_lookup",
    IntentType.CROSS_CORP_MACRO.value: "cross_corp_macro_lookup",
    IntentType.CROSS_FUND_CORP.value: "cross_fund_corp_lookup",
    IntentType.GENERAL_INQUIRY.value: "comprehensive_fund_lookup",
}


def _format_master_ids(master_node_ids: list[str]) -> str:
    """다중 Entry Node를 Gremlin g.V() 바인딩 형태로 전처리."""
    return ", ".join(f"'{escape_gremlin_param(nid)}'" for nid in master_node_ids)


def _bind_multi_ids(template: GremlinTemplate, master_node_ids: list[str]) -> str:
    """다중 ID 템플릿 바인딩 — {master_ids} 플레이스홀더 치환."""
    ids_str = _format_master_ids(master_node_ids)
    return template.gremlin.replace("{master_ids}", ids_str)


class TemplateRouter:
    """Intent → Gremlin 템플릿 매핑 라우터."""

    def route(self, intent, master_node_ids: list[str]) -> ChainResult | None:
        """Intent → 적합한 Gremlin 템플릿 매핑. 매핑 실패 시 None."""
        template_id = INTENT_TO_TEMPLATE.get(intent.type.value)
        if not template_id or not master_node_ids:
            return None

        # macro_rating_status requires MACRO_WeeklyReport as entry node;
        # entry resolver often resolves to wrong node type, so use
        # label-based vertex scan as fallback.
        if intent.type.value == "macro_rating_status":
            has_wr = any(mid.startswith("MACRO_WeeklyReport#") for mid in master_node_ids)
            if not has_wr:
                return self._route_rating_status_scan(template_id, master_node_ids)

        # corp_credit without specific company entity → aggregate query
        # Route to rating status scan to find ALL rating changes
        if intent.type.value == "corp_credit":
            has_company = any(
                e.type.value == "company_name" for e in (intent.entities or [])
            )
            if not has_company:
                return self._route_rating_status_scan(template_id, master_node_ids)

        # macro_spread without MACRO_Sector entry → scan all sectors
        if intent.type.value == "macro_spread":
            has_sector = any(mid.startswith("MACRO_Sector#") for mid in master_node_ids)
            if not has_sector:
                return self._route_spread_scan(template_id, master_node_ids)

        # macro_trend without MACRO_WeeklyReport entry → scan via report
        if intent.type.value == "macro_trend":
            has_report = any(mid.startswith("MACRO_WeeklyReport#") for mid in master_node_ids)
            if not has_report:
                return self._route_trend_via_report(template_id, master_node_ids)

        # corp_industry without company entity → scan from entry nodes
        if intent.type.value == "corp_industry":
            has_company = any(
                e.type.value == "company_name" for e in (intent.entities or [])
            )
            if not has_company:
                return self._route_industry_scan(template_id, master_node_ids)

        master_id = master_node_ids[0]
        template = TEMPLATE_POOL[template_id]
        params = {"master_id": master_id}
        gremlin_query = bind_params(template, params)

        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params=params,
            max_depth=template.max_depth,
            entry_node_ids=master_node_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def _route_rating_status_scan(
        self, template_id: str, original_ids: list[str],
    ) -> ChainResult:
        """Fallback for macro_rating_status/corp_credit: scan MACRO_WeeklyReport nodes."""
        gremlin_query = (
            "g.V().hasLabel('MACRO_WeeklyReport').limit(1).as('start').union("
            "identity(),"
            "outE('CONTAINS_RATING_CHANGE').inV().as('change'),"
            "outE('HAS_INVESTOR_FLOW').inV().as('flow'),"
            "outE('RECOMMENDS_STRATEGY').inV().as('strategy'),"
            "inE('PUBLISHED_IN').outV().as('indicator')"
            ").path().by(elementMap())"
        )
        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params={},
            max_depth=2,
            entry_node_ids=original_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def _route_spread_scan(
        self, template_id: str, original_ids: list[str],
    ) -> ChainResult:
        """Scan all MACRO_Sector → CreditSpread for aggregate spread queries."""
        gremlin_query = (
            "g.V().hasLabel('MACRO_Sector').as('sector')"
            ".outE('HAS_SPREAD').inV().as('spread')"
            ".path().by(elementMap())"
        )
        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params={},
            max_depth=1,
            entry_node_ids=original_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def _route_trend_via_report(
        self, template_id: str, original_ids: list[str],
    ) -> ChainResult:
        """Scan MACRO_WeeklyReport for trend/strategy when entry node is wrong type."""
        gremlin_query = (
            "g.V().hasLabel('MACRO_WeeklyReport').limit(1).as('report').union("
            "identity(),"
            "outE('RECOMMENDS_STRATEGY').inV().as('strategy'),"
            "outE('CONTAINS_RATING_CHANGE').inV().as('change'),"
            "outE('HAS_INVESTOR_FLOW').inV().as('flow'),"
            "inE('PUBLISHED_IN').outV().as('indicator')"
            ").path().by(elementMap())"
        )
        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params={},
            max_depth=2,
            entry_node_ids=original_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def _route_industry_scan(
        self, template_id: str, original_ids: list[str],
    ) -> ChainResult:
        """Broader industry scan: entry nodes + reverse BELONGS_TO + metrics."""
        ids_str = _format_master_ids(original_ids)
        gremlin_query = (
            f"g.V({ids_str}).as('start').union("
            "identity(),"
            "inE('BELONGS_TO').outV().as('company'),"
            "inE('BELONGS_TO').outV().outE('HAS_METRIC').inV().as('metric')"
            ").path().by(elementMap())"
        )
        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params={},
            max_depth=2,
            entry_node_ids=original_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def build_comprehensive_fallback(
        self, namespace: str, master_node_ids: list[str],
    ) -> ChainResult | None:
        """네임스페이스별 종합 탐색 fallback."""
        if not master_node_ids:
            return None

        ns_map = {
            "FUND_": "comprehensive_fund_lookup",
            "CORP_": "comprehensive_corp_lookup",
            "MACRO_": "comprehensive_macro_lookup",
        }
        template_id = ns_map.get(namespace)
        if not template_id:
            return None

        template = TEMPLATE_POOL[template_id]
        gremlin_query = _bind_multi_ids(template, master_node_ids)

        execution = TemplateExecution(
            template_id=template_id,
            gremlin_query=gremlin_query,
            params={},
            max_depth=template.max_depth,
            entry_node_ids=master_node_ids,
        )
        return ChainResult(executions=[execution], chain_order=[template_id])

    def build_neighborhood_fallback(
        self, master_node_ids: list[str],
    ) -> ChainResult | None:
        """1-hop 이웃 탐색 fallback."""
        if not master_node_ids:
            return None

        template = TEMPLATE_POOL["neighborhood_lookup"]
        gremlin_query = _bind_multi_ids(template, master_node_ids)

        execution = TemplateExecution(
            template_id="neighborhood_lookup",
            gremlin_query=gremlin_query,
            params={},
            max_depth=1,
            entry_node_ids=master_node_ids,
        )
        return ChainResult(executions=[execution], chain_order=["neighborhood_lookup"])
