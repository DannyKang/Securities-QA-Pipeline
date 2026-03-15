"""Intent classification models for Unit 2: Hybrid Search Engine."""

from enum import Enum

from pydantic import BaseModel


class IntentType(str, Enum):
    # ── FUND_ Domain (7종) ──
    FUND_PERFORMANCE = "fund_performance"
    FUND_FEE = "fund_fee"
    FUND_HOLDING = "fund_holding"
    FUND_RISK = "fund_risk"
    FUND_MANAGER = "fund_manager"
    FUND_OVERVIEW = "fund_overview"
    FUND_COMPARISON = "fund_comparison"

    # ── CORP_ Domain (5종) ──
    CORP_FINANCIAL = "corp_financial"
    CORP_CREDIT = "corp_credit"
    CORP_STRUCTURE = "corp_structure"
    CORP_INDUSTRY = "corp_industry"
    CORP_OVERVIEW = "corp_overview"

    # ── MACRO_ Domain (5종) ──
    MACRO_RATE = "macro_rate"
    MACRO_EVENT = "macro_event"
    MACRO_SPREAD = "macro_spread"
    MACRO_TREND = "macro_trend"
    MACRO_RATING_STATUS = "macro_rating_status"

    # ── Cross-Domain (3종) ──
    CROSS_FUND_MACRO = "cross_fund_macro"
    CROSS_CORP_MACRO = "cross_corp_macro"
    CROSS_FUND_CORP = "cross_fund_corp"

    # ── General ──
    GENERAL_INQUIRY = "general_inquiry"


class EntityType(str, Enum):
    FUND_NAME = "fund_name"
    COMPANY_NAME = "company_name"
    INDICATOR = "indicator"


class Entity(BaseModel):
    name: str
    type: EntityType
    value: str
    confidence: float = 1.0


class Intent(BaseModel):
    type: IntentType
    confidence: float
    domains: list[str]
    entities: list[Entity]
    complexity: str = "simple"
    is_cross_domain: bool = False


INTENT_DOMAIN_MAP: dict[IntentType, list[str]] = {
    IntentType.FUND_PERFORMANCE:    ["FUND_"],
    IntentType.FUND_FEE:            ["FUND_"],
    IntentType.FUND_HOLDING:        ["FUND_"],
    IntentType.FUND_RISK:           ["FUND_"],
    IntentType.FUND_MANAGER:        ["FUND_"],
    IntentType.FUND_OVERVIEW:       ["FUND_"],
    IntentType.FUND_COMPARISON:     ["FUND_"],
    IntentType.CORP_FINANCIAL:      ["CORP_"],
    IntentType.CORP_CREDIT:         ["CORP_"],
    IntentType.CORP_STRUCTURE:      ["CORP_"],
    IntentType.CORP_INDUSTRY:       ["CORP_"],
    IntentType.CORP_OVERVIEW:       ["CORP_"],
    IntentType.MACRO_RATE:          ["MACRO_"],
    IntentType.MACRO_EVENT:         ["MACRO_"],
    IntentType.MACRO_SPREAD:        ["MACRO_"],
    IntentType.MACRO_TREND:         ["MACRO_"],
    IntentType.MACRO_RATING_STATUS: ["MACRO_"],
    IntentType.CROSS_FUND_MACRO:    ["FUND_", "MACRO_"],
    IntentType.CROSS_CORP_MACRO:    ["CORP_", "MACRO_"],
    IntentType.CROSS_FUND_CORP:     ["FUND_", "CORP_"],
    IntentType.GENERAL_INQUIRY:     ["FUND_", "CORP_", "MACRO_"],
}

DOMAIN_NODE_TYPES: dict[str, list[str]] = {
    "FUND_": [
        "FUND_Product", "FUND_Class", "FUND_Fee", "FUND_Holding",
        "FUND_Performance", "FUND_Risk", "FUND_Manager",
        "FUND_Strategy", "FUND_Benchmark", "FUND_Classification",
    ],
    "CORP_": [
        "CORP_Company", "CORP_Financial", "CORP_CreditRating",
        "CORP_Industry", "CORP_Subsidiary", "CORP_CreditChange",
    ],
    "MACRO_": [
        "MACRO_Indicator", "MACRO_Trend", "MACRO_Event",
        "MACRO_CreditSpread", "MACRO_RatingChange", "MACRO_Sector",
        "MACRO_WeeklyReport",
    ],
}
