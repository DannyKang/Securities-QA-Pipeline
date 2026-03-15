"""Stage 3 – Intent classification + data-source routing."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.models.intent import Entity, Intent, RetrievalPlan

logger = logging.getLogger(__name__)

# --- Intent keyword mappings ---
_INTENT_KEYWORDS: dict[str, list[str]] = {
    "etf_fee": ["수수료", "보수", "비용", "총보수", "TER", "expense"],
    "etf_performance": ["수익률", "성과", "리턴", "return", "performance"],
    "etf_nav": ["기준가", "NAV", "순자산", "iNAV"],
    "etf_distribution": ["배당", "분배금", "배당금", "distribution"],
    "etf_holdings": ["보유종목", "구성종목", "포트폴리오", "holdings", "편입"],
    "etf_overview": ["개요", "정보", "소개", "알려줘"],
    "etf_comparison": ["비교", "차이", "vs", "VS", "대비"],
    "etf_risk": ["리스크", "위험", "변동성", "risk", "MDD"],
    "etf_strategy": ["운용전략", "투자전략", "전략", "strategy", "운용", "섹터", "투자대상", "투자자산"],
    "etf_general": [],
}

# --- Intent -> RetrievalPlan mapping ---
_INTENT_TO_PLAN: dict[str, RetrievalPlan] = {
    "etf_fee": RetrievalPlan.RDB_ONLY,
    "etf_performance": RetrievalPlan.RDB_ONLY,
    "etf_nav": RetrievalPlan.RDB_ONLY,
    "etf_distribution": RetrievalPlan.RDB_ONLY,
    "etf_holdings": RetrievalPlan.RDB_FIRST,
    "etf_overview": RetrievalPlan.RDB_FIRST,
    "etf_comparison": RetrievalPlan.HYBRID,
    "etf_risk": RetrievalPlan.HYBRID,
    "etf_strategy": RetrievalPlan.GRAPH,
    "etf_general": RetrievalPlan.HYBRID,
}

# --- ETF brand prefixes for entity extraction ---
_ETF_BRANDS = [
    "TIGER", "KODEX", "KBSTAR", "ARIRANG", "HANARO", "SOL", "ACE",
    "KOSEF", "TIMEFOLIO", "WOORI", "PLUS", "BNK",
]

# Korean particle removal (조사 제거)
_PARTICLES = re.compile(r"(의|를|을|이|가|은|는|에|에서|으로|로|와|과|도|만|까지|부터|에게|한테)$")


class IntentClassifier:
    """Keyword-based intent classifier with entity extraction."""

    def classify(self, query: str, expanded_query: str = "") -> Intent:
        text = expanded_query or query
        lower = text.lower()

        # 1. Intent classification by keyword matching
        intent_type = "etf_general"
        best_confidence = 0.0
        for itype, keywords in _INTENT_KEYWORDS.items():
            if not keywords:
                continue
            hits = sum(1 for kw in keywords if kw.lower() in lower)
            if hits > 0:
                conf = min(hits / len(keywords) + 0.4, 1.0)
                if conf > best_confidence:
                    best_confidence = conf
                    intent_type = itype

        # 2. Entity extraction
        entities = self._extract_entities(query)

        # 3. Complexity / cross-domain
        is_comparison = intent_type == "etf_comparison"
        complexity = "complex" if is_comparison or len(entities) > 1 else "simple"

        return Intent(
            type=intent_type,
            confidence=best_confidence if best_confidence > 0 else 0.3,
            original_query=query,
            domains=["etf"],
            entities=entities,
            complexity=complexity,
            is_cross_domain=False,
            retrieval_plan=_INTENT_TO_PLAN.get(intent_type, RetrievalPlan.HYBRID),
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _extract_entities(query: str) -> list[Entity]:
        entities: list[Entity] = []
        tokens = query.split()

        i = 0
        while i < len(tokens):
            token = tokens[i]
            # Check if token starts with a known ETF brand
            matched_brand = None
            for brand in _ETF_BRANDS:
                if token.upper().startswith(brand):
                    matched_brand = brand
                    break

            if matched_brand:
                # Collect contiguous tokens for the product name
                parts = [token]
                j = i + 1
                while j < len(tokens):
                    next_tok = tokens[j]
                    # Stop if next token is a keyword or too short to be part of name
                    clean = _PARTICLES.sub("", next_tok)
                    if any(
                        kw in clean.lower()
                        for kwlist in _INTENT_KEYWORDS.values()
                        for kw in kwlist
                        if kw
                    ):
                        break
                    if len(clean) <= 1:
                        break
                    parts.append(clean)
                    j += 1

                name = " ".join(parts)
                # Remove trailing particles from the whole name
                name = _PARTICLES.sub("", name).strip()
                entities.append(
                    Entity(name=name, type="product_name", value=name, confidence=0.9)
                )
                i = j
            else:
                i += 1

        return entities
