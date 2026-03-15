"""T-Box v3 Schema — 30 NodeTypes, 34 EdgeTypes, Direction Registry."""

from enum import Enum


class NodeType(str, Enum):
    # FUND_ Domain (14)
    FUND_PRODUCT = "FUND_Product"
    FUND_CLASS = "FUND_Class"
    FUND_FEE = "FUND_Fee"
    FUND_RISK = "FUND_Risk"
    FUND_BENCHMARK = "FUND_Benchmark"
    FUND_STRATEGY = "FUND_Strategy"
    FUND_HOLDING = "FUND_Holding"
    FUND_PERFORMANCE = "FUND_Performance"
    FUND_MANAGER = "FUND_Manager"
    FUND_CLASSIFICATION = "FUND_Classification"
    FUND_RISK_FACTOR = "FUND_RiskFactor"
    FUND_COST_PROJECTION = "FUND_CostProjection"
    FUND_HEDGE_POLICY = "FUND_HedgePolicy"
    FUND_PRODUCT_FAMILY = "FUND_ProductFamily"
    # CORP_ Domain (7)
    CORP_COMPANY = "CORP_Company"
    CORP_INDUSTRY = "CORP_Industry"
    CORP_CREDIT_RATING = "CORP_CreditRating"
    CORP_CREDIT_CHANGE = "CORP_CreditChange"
    CORP_FINANCIAL_METRIC = "CORP_FinancialMetric"
    CORP_SUBSIDIARY = "CORP_Subsidiary"
    CORP_OPERATIONAL_METRIC = "CORP_OperationalMetric"
    # MACRO_ Domain (9)
    MACRO_INDICATOR = "MACRO_Indicator"
    MACRO_TREND = "MACRO_Trend"
    MACRO_EVENT = "MACRO_Event"
    MACRO_CREDIT_SPREAD = "MACRO_CreditSpread"
    MACRO_SECTOR = "MACRO_Sector"
    MACRO_RATING_CHANGE = "MACRO_RatingChange"
    MACRO_WEEKLY_REPORT = "MACRO_WeeklyReport"
    MACRO_STRATEGY = "MACRO_Strategy"
    MACRO_INVESTOR_FLOW = "MACRO_InvestorFlow"


class EdgeType(str, Enum):
    # FUND_ Intra-Domain (13)
    HAS_CLASS = "HAS_CLASS"
    HAS_FEE = "HAS_FEE"
    HAS_RISK = "HAS_RISK"
    TRACKS_INDEX = "TRACKS_INDEX"
    HAS_STRATEGY = "HAS_STRATEGY"
    HAS_HOLDING = "HAS_HOLDING"
    HAS_PERFORMANCE = "HAS_PERFORMANCE"
    MANAGED_BY = "MANAGED_BY"
    HAS_CLASSIFICATION = "HAS_CLASSIFICATION"
    HAS_RISK_FACTOR = "HAS_RISK_FACTOR"
    HAS_COST_PROJECTION = "HAS_COST_PROJECTION"
    HAS_HEDGE_POLICY = "HAS_HEDGE_POLICY"
    BELONGS_TO_FAMILY = "BELONGS_TO_FAMILY"
    # CORP_ Intra-Domain (7)
    BELONGS_TO = "BELONGS_TO"
    HAS_RATING = "HAS_RATING"
    HAS_CREDIT_CHANGE = "HAS_CREDIT_CHANGE"
    HAS_METRIC = "HAS_METRIC"
    HAS_SUBSIDIARY = "HAS_SUBSIDIARY"
    PEER_OF = "PEER_OF"
    HAS_OPERATIONAL_METRIC = "HAS_OPERATIONAL_METRIC"
    # MACRO_ Intra-Domain (8)
    SHOWS_TREND = "SHOWS_TREND"
    TRIGGERS = "TRIGGERS"
    HAS_SPREAD = "HAS_SPREAD"
    CONTAINS_RATING_CHANGE = "CONTAINS_RATING_CHANGE"
    PUBLISHED_IN = "PUBLISHED_IN"
    RECOMMENDS_STRATEGY = "RECOMMENDS_STRATEGY"
    HAS_INVESTOR_FLOW = "HAS_INVESTOR_FLOW"
    # Cross-Domain Bridge (6)
    REFERS_TO = "REFERS_TO"
    IMPACTS = "IMPACTS"
    MENTIONS = "MENTIONS"
    CORRESPONDS_TO = "CORRESPONDS_TO"
    MAPPED_TO = "MAPPED_TO"
    SUBSIDIARY_HELD_BY = "SUBSIDIARY_HELD_BY"


# Edge Direction Registry — (source_type, target_type)
EDGE_DEFINITIONS: dict[EdgeType, tuple[NodeType, NodeType]] = {
    # FUND_ Intra-Domain
    EdgeType.HAS_CLASS:              (NodeType.FUND_PRODUCT, NodeType.FUND_CLASS),
    EdgeType.HAS_FEE:                (NodeType.FUND_CLASS, NodeType.FUND_FEE),
    EdgeType.HAS_RISK:               (NodeType.FUND_PRODUCT, NodeType.FUND_RISK),
    EdgeType.TRACKS_INDEX:           (NodeType.FUND_PRODUCT, NodeType.FUND_BENCHMARK),
    EdgeType.HAS_STRATEGY:           (NodeType.FUND_PRODUCT, NodeType.FUND_STRATEGY),
    EdgeType.HAS_HOLDING:            (NodeType.FUND_PRODUCT, NodeType.FUND_HOLDING),
    EdgeType.HAS_PERFORMANCE:        (NodeType.FUND_CLASS, NodeType.FUND_PERFORMANCE),
    EdgeType.MANAGED_BY:             (NodeType.FUND_PRODUCT, NodeType.FUND_MANAGER),
    EdgeType.HAS_CLASSIFICATION:     (NodeType.FUND_PRODUCT, NodeType.FUND_CLASSIFICATION),
    EdgeType.HAS_RISK_FACTOR:        (NodeType.FUND_PRODUCT, NodeType.FUND_RISK_FACTOR),
    EdgeType.HAS_COST_PROJECTION:    (NodeType.FUND_CLASS, NodeType.FUND_COST_PROJECTION),
    EdgeType.HAS_HEDGE_POLICY:       (NodeType.FUND_PRODUCT, NodeType.FUND_HEDGE_POLICY),
    EdgeType.BELONGS_TO_FAMILY:      (NodeType.FUND_PRODUCT, NodeType.FUND_PRODUCT_FAMILY),
    # CORP_ Intra-Domain
    EdgeType.BELONGS_TO:             (NodeType.CORP_COMPANY, NodeType.CORP_INDUSTRY),
    EdgeType.HAS_RATING:             (NodeType.CORP_COMPANY, NodeType.CORP_CREDIT_RATING),
    EdgeType.HAS_CREDIT_CHANGE:      (NodeType.CORP_COMPANY, NodeType.CORP_CREDIT_CHANGE),
    EdgeType.HAS_METRIC:             (NodeType.CORP_COMPANY, NodeType.CORP_FINANCIAL_METRIC),
    EdgeType.HAS_SUBSIDIARY:         (NodeType.CORP_COMPANY, NodeType.CORP_SUBSIDIARY),
    EdgeType.PEER_OF:                (NodeType.CORP_COMPANY, NodeType.CORP_COMPANY),
    EdgeType.HAS_OPERATIONAL_METRIC: (NodeType.CORP_COMPANY, NodeType.CORP_OPERATIONAL_METRIC),
    # MACRO_ Intra-Domain
    EdgeType.SHOWS_TREND:            (NodeType.MACRO_INDICATOR, NodeType.MACRO_TREND),
    EdgeType.TRIGGERS:               (NodeType.MACRO_EVENT, NodeType.MACRO_TREND),
    EdgeType.HAS_SPREAD:             (NodeType.MACRO_SECTOR, NodeType.MACRO_CREDIT_SPREAD),
    EdgeType.CONTAINS_RATING_CHANGE: (NodeType.MACRO_WEEKLY_REPORT, NodeType.MACRO_RATING_CHANGE),
    EdgeType.PUBLISHED_IN:           (NodeType.MACRO_INDICATOR, NodeType.MACRO_WEEKLY_REPORT),  # Also MACRO_Event (see EDGE_ALT_SOURCES)
    EdgeType.RECOMMENDS_STRATEGY:    (NodeType.MACRO_WEEKLY_REPORT, NodeType.MACRO_STRATEGY),
    EdgeType.HAS_INVESTOR_FLOW:      (NodeType.MACRO_WEEKLY_REPORT, NodeType.MACRO_INVESTOR_FLOW),
    # Cross-Domain Bridge
    EdgeType.REFERS_TO:              (NodeType.FUND_HOLDING, NodeType.CORP_COMPANY),
    EdgeType.IMPACTS:                (NodeType.MACRO_TREND, NodeType.CORP_INDUSTRY),
    EdgeType.MENTIONS:               (NodeType.MACRO_WEEKLY_REPORT, NodeType.CORP_COMPANY),
    EdgeType.CORRESPONDS_TO:         (NodeType.MACRO_RATING_CHANGE, NodeType.CORP_CREDIT_CHANGE),
    EdgeType.MAPPED_TO:              (NodeType.CORP_INDUSTRY, NodeType.MACRO_SECTOR),
    EdgeType.SUBSIDIARY_HELD_BY:     (NodeType.CORP_SUBSIDIARY, NodeType.FUND_HOLDING),
}

# Edges with multiple valid source types (override EDGE_DEFINITIONS source check)
EDGE_ALT_SOURCES: dict[EdgeType, frozenset[NodeType]] = {
    EdgeType.PUBLISHED_IN: frozenset({NodeType.MACRO_INDICATOR, NodeType.MACRO_EVENT}),
}

# Node Required Properties (per NodeType)
NODE_REQUIRED_PROPERTIES: dict[NodeType, list[str]] = {
    NodeType.FUND_PRODUCT:          ["name", "code", "listing_date", "fund_type"],
    NodeType.FUND_CLASS:            ["class_name", "sales_channel", "fee_structure_type"],
    NodeType.FUND_FEE:              ["fee_type", "rate", "unit"],
    NodeType.FUND_RISK:             ["grade", "label"],
    NodeType.FUND_BENCHMARK:        ["index_name", "index_provider", "benchmark_type"],
    NodeType.FUND_STRATEGY:         ["strategy_summary", "strategy_detail"],
    NodeType.FUND_HOLDING:          ["company_name", "weight", "category"],
    NodeType.FUND_PERFORMANCE:      ["period", "return_rate", "period_start", "period_end"],
    NodeType.FUND_MANAGER:          ["manager_name", "birth_year", "title", "fund_count", "aum", "experience_years"],
    NodeType.FUND_CLASSIFICATION:   ["investment_type", "structure", "opening_type", "addition_type"],
    NodeType.FUND_RISK_FACTOR:      ["risk_name", "risk_category", "risk_description"],
    NodeType.FUND_COST_PROJECTION:  ["class_name", "investment_amount", "period_1y", "period_3y", "period_5y", "period_10y", "unit"],
    NodeType.FUND_HEDGE_POLICY:     ["hedge_status", "hedge_method", "target_ratio", "description"],
    NodeType.FUND_PRODUCT_FAMILY:   ["family_name", "brand", "product_list", "product_count"],
    NodeType.CORP_COMPANY:          ["name", "description", "established_year"],
    NodeType.CORP_INDUSTRY:         ["industry_name"],
    NodeType.CORP_CREDIT_RATING:    ["target", "grade", "outlook", "rating_agency", "evaluation_date"],
    NodeType.CORP_CREDIT_CHANGE:    ["change_type", "grade_before", "grade_after", "outlook_before", "outlook_after", "change_date", "rating_agency"],
    NodeType.CORP_FINANCIAL_METRIC: ["metric_name", "value", "unit", "period", "period_type", "fiscal_basis"],
    NodeType.CORP_SUBSIDIARY:       ["subsidiary_name", "ownership_pct", "acquisition_date"],
    NodeType.CORP_OPERATIONAL_METRIC: ["metric_name", "value", "unit", "as_of_date", "breakdown"],
    NodeType.MACRO_INDICATOR:       ["indicator_name", "current_value", "unit", "as_of_date"],
    NodeType.MACRO_TREND:           ["direction", "magnitude", "period"],
    NodeType.MACRO_EVENT:           ["event_name", "event_date", "event_category"],
    NodeType.MACRO_CREDIT_SPREAD:   ["sector", "grade", "maturity", "spread_bp", "yield_pct", "weekly_change_bp", "as_of_date"],
    NodeType.MACRO_SECTOR:          ["sector_name", "issuance_volume", "maturity_volume", "net_issuance"],
    NodeType.MACRO_RATING_CHANGE:   ["company_name", "change_type", "grade_before", "grade_after", "rating_agency", "change_date"],
    NodeType.MACRO_WEEKLY_REPORT:   ["report_title", "date_range", "authors"],
    NodeType.MACRO_STRATEGY:        ["strategy_name", "recommendation", "target_instruments", "rationale", "risk_context"],
    NodeType.MACRO_INVESTOR_FLOW:   ["investor_type", "instrument_type", "net_amount", "unit", "as_of_date"],
}

# Common source metadata fields (every node must have these)
SOURCE_METADATA_FIELDS = [
    "source_text",
    "source_page",
    "source_section_id",
    "confidence",
    "document_id",
    "source_document_type",
]
