"""Stage 3 – Intent classification + data-source routing.

Three-tier strategy:
  Tier 1: Lightweight keyword hint extraction (~0 ms)
  Tier 2: Semantic Router – embedding cosine similarity (~1 ms)
  Tier 3: Structured LLM Judge – Bedrock JSON output (conditional, ~1-2 s)
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional

from app.clients.embedding_client import EmbeddingClient
from app.config import settings
from app.models.intent import (
    Entity,
    Fallback,
    Intent,
    IntentFamily,
    Needs,
    RetrievalPlan,
    RoutingDecision,
    RouteType,
    route_to_plan,
)
from app.pipeline.hint_extractor import HintExtractor, HintResult
from app.pipeline.semantic_router import SemanticRouter, SemanticRouterResult

logger = logging.getLogger(__name__)

# ── Legacy intent keyword mappings (kept for entity extraction & compat) ──

_INTENT_KEYWORDS: Dict[str, List[str]] = {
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

# Legacy intent -> family mapping for backward compatibility
_LEGACY_INTENT_TO_FAMILY: Dict[str, IntentFamily] = {
    "etf_fee": IntentFamily.STRUCTURED_FACT,
    "etf_performance": IntentFamily.STRUCTURED_FACT,
    "etf_nav": IntentFamily.STRUCTURED_FACT,
    "etf_distribution": IntentFamily.STRUCTURED_FACT,
    "etf_holdings": IntentFamily.MIXED_FACT_PLUS_CONTEXT,
    "etf_overview": IntentFamily.MIXED_FACT_PLUS_CONTEXT,
    "etf_comparison": IntentFamily.MIXED_FULL,
    "etf_risk": IntentFamily.MIXED_FACT_PLUS_CONTEXT,
    "etf_strategy": IntentFamily.RELATIONAL_REASONING,
    "etf_general": IntentFamily.AMBIGUOUS,
}

_LEGACY_INTENT_TO_ROUTE: Dict[str, RouteType] = {
    "etf_fee": RouteType.SQL_ONLY,
    "etf_performance": RouteType.SQL_ONLY,
    "etf_nav": RouteType.SQL_ONLY,
    "etf_distribution": RouteType.SQL_ONLY,
    "etf_holdings": RouteType.SQL_THEN_VECTOR,
    "etf_overview": RouteType.SQL_THEN_VECTOR,
    "etf_comparison": RouteType.PARALLEL_ALL,
    "etf_risk": RouteType.SQL_THEN_VECTOR,
    "etf_strategy": RouteType.GRAPH_ONLY,
    "etf_general": RouteType.CLARIFY_OR_TOP2_FANOUT,
}

_VALID_INTENTS = set(_INTENT_KEYWORDS.keys())

_VALID_FAMILIES = {f.value for f in IntentFamily}
_VALID_ROUTES = {r.value for r in RouteType}

# ── ETF brand prefixes for entity extraction ──

_ETF_BRANDS = [
    "TIGER", "KODEX", "KBSTAR", "ARIRANG", "HANARO", "SOL", "ACE",
    "KOSEF", "TIMEFOLIO", "WOORI", "PLUS", "BNK",
]

_PARTICLES = re.compile(
    r"(의|를|을|이|가|은|는|에|에서|으로|로|와|과|도|만|까지|부터|에게|한테)$"
)

# ── LLM Judge system prompt ──

_LLM_JUDGE_SYSTEM_PROMPT = """당신은 증권 상품 QA 시스템의 라우팅 판단 전문가입니다.
사용자 질의를 분석하여 최적의 검색 전략을 JSON으로 결정하세요.

## 사용 가능한 데이터 소스
- RDB (Aurora PostgreSQL): 정형 마스터 데이터 (수수료, 수익률, 기준가, 배당 등)
- Vector DB (OpenSearch): 투자설명서, 신용평가 보고서 등 비정형 문서 의미 검색
- Graph DB (Neptune): Lexical Graph 기반 엔티티 관계, 연결 구조 탐색

## 라우팅 규칙
- 정확한 수치/팩트 질문 -> sql_only
- 문서 설명/근거/요약 질문 -> vector_only
- 관계/연결/구조 질문 -> graph_only
- 수치 + 문서 근거 -> sql_then_vector
- 관계 + 문서 근거 -> graph_then_vector
- 모든 소스 필요 -> parallel_all
- 모호한 질문 -> clarify_or_top2_fanout

## 응답 형식
반드시 아래 JSON 형식으로만 응답하세요. 다른 텍스트는 포함하지 마세요.
```json
{
  "intent_family": "structured_fact",
  "route": "sql_only",
  "confidence": 0.9,
  "entities": [{"name": "TIGER 미국S&P500", "type": "product_name"}],
  "needs": {"exact_value": true, "semantic_context": false, "relation_traversal": false},
  "fallback": {"strategy": "none", "secondary_route": null},
  "reason": "판단 사유"
}
```"""


# ── IntentFamily -> Needs default mapping ──

_FAMILY_TO_NEEDS: Dict[IntentFamily, Needs] = {
    IntentFamily.STRUCTURED_FACT: Needs(exact_value=True),
    IntentFamily.SEMANTIC_LOOKUP: Needs(semantic_context=True),
    IntentFamily.RELATIONAL_REASONING: Needs(relation_traversal=True),
    IntentFamily.MIXED_FACT_PLUS_CONTEXT: Needs(exact_value=True, semantic_context=True),
    IntentFamily.MIXED_RELATION_PLUS_CONTEXT: Needs(relation_traversal=True, semantic_context=True),
    IntentFamily.MIXED_FULL: Needs(exact_value=True, semantic_context=True, relation_traversal=True),
    IntentFamily.AMBIGUOUS: Needs(semantic_context=True),
}


# ── Secondary route heuristic ──

_SECONDARY_ROUTES: Dict[RouteType, RouteType] = {
    RouteType.SQL_ONLY: RouteType.SQL_THEN_VECTOR,
    RouteType.VECTOR_ONLY: RouteType.SQL_THEN_VECTOR,
    RouteType.GRAPH_ONLY: RouteType.GRAPH_THEN_VECTOR,
    RouteType.SQL_THEN_VECTOR: RouteType.PARALLEL_ALL,
    RouteType.GRAPH_THEN_VECTOR: RouteType.PARALLEL_ALL,
    RouteType.PARALLEL_ALL: RouteType.SQL_THEN_VECTOR,
    RouteType.CLARIFY_OR_TOP2_FANOUT: RouteType.SQL_THEN_VECTOR,
}


class IntentClassifier:
    """Three-tier intent classifier with semantic routing.

    Tier 1: Lightweight keyword hint extraction
    Tier 2: Semantic Router (embedding cosine similarity)
    Tier 3: Structured LLM Judge (Bedrock, conditional)
    """

    def __init__(
        self,
        embedding_client: Optional[EmbeddingClient] = None,
        bedrock_client: Any = None,
        model_id: str = "",
    ) -> None:
        self._hint_extractor = HintExtractor()
        self._semantic_router = SemanticRouter(embedding_client) if embedding_client else None
        self._bedrock = bedrock_client
        self._model_id = model_id
        self._classification_method = "rule_fallback"

    def initialize(self) -> None:
        """Pre-compute exemplar embeddings. Call once at app startup."""
        if self._semantic_router:
            self._semantic_router.initialize()
            if self._semantic_router.available:
                logger.info("IntentClassifier: SemanticRouter initialized")
            else:
                logger.warning("IntentClassifier: SemanticRouter unavailable, will use fallback tiers")
        else:
            logger.info("IntentClassifier: No embedding client, SemanticRouter disabled")

    @property
    def classification_method(self) -> str:
        """Last classification method used (for evidence/logging)."""
        return self._classification_method

    # ==================================================================
    # Public API
    # ==================================================================

    def classify(
        self,
        query: str,
        expanded_query: str = "",
        query_vector: Optional[List[float]] = None,
    ) -> Intent:
        """Classify query intent using the 3-tier routing pipeline."""

        # ── Tier 1: Hint extraction ──
        hints = self._hint_extractor.extract(query)

        # ── Entity extraction ──
        entities = self._extract_entities(query)

        # ── Tier 2: Semantic Router ──
        semantic_result: Optional[SemanticRouterResult] = None
        routing_decision: Optional[RoutingDecision] = None

        if query_vector and self._semantic_router and self._semantic_router.available:
            semantic_result = self._semantic_router.classify(query_vector)

        if semantic_result and semantic_result.confidence >= settings.semantic_router_threshold:
            routing_decision = self._build_decision_from_semantic(
                semantic_result, hints, entities,
            )
            self._classification_method = "semantic_router"
            logger.debug(
                "Tier 2 accepted: route=%s conf=%.3f",
                routing_decision.route.value,
                routing_decision.confidence,
            )
        else:
            # ── Tier 3: LLM Judge (conditional) ──
            if self._bedrock and self._bedrock.available:
                routing_decision = self._llm_judge(query, hints, semantic_result, entities)
                if routing_decision:
                    self._classification_method = "llm_judge"

            # ── Rule-based fallback ──
            if routing_decision is None:
                routing_decision = self._rule_fallback(hints, entities)
                self._classification_method = "rule_fallback"

        # ── Apply confidence policy (fan-out / safe fallback) ──
        routing_decision = self._apply_confidence_policy(routing_decision, semantic_result)

        # ── Merge LLM-extracted entities into routing_decision ──
        if routing_decision.entities and entities:
            existing = {e.name for e in entities}
            for re_ent in routing_decision.entities:
                if re_ent.name not in existing:
                    entities.append(re_ent)
        routing_decision.entities = entities

        # ── Build Intent (backward compatible) ──
        legacy_type = self._infer_legacy_type(routing_decision.intent_family, hints)
        legacy_plan = route_to_plan(routing_decision.route)

        return Intent(
            type=legacy_type,
            intent_family=routing_decision.intent_family,
            confidence=routing_decision.confidence,
            original_query=query,
            domains=self._detect_domains(query, entities),
            entities=entities,
            complexity=self._infer_complexity(routing_decision, entities),
            is_cross_domain=len(self._detect_domains(query, entities)) > 1,
            retrieval_plan=legacy_plan,
            routing_decision=routing_decision,
        )

    # ==================================================================
    # Tier 2 helpers
    # ==================================================================

    @staticmethod
    def _build_decision_from_semantic(
        sr: SemanticRouterResult,
        hints: HintResult,
        entities: List[Entity],
    ) -> RoutingDecision:
        family = sr.intent_family
        needs = _FAMILY_TO_NEEDS.get(family, Needs(semantic_context=True))
        return RoutingDecision(
            intent_family=family,
            route=sr.route,
            confidence=sr.confidence,
            entities=list(entities),
            needs=needs,
            fallback=Fallback(strategy="none"),
            reason=f"Semantic Router top-1 (score={sr.confidence:.3f})",
        )

    # ==================================================================
    # Tier 3: LLM Judge
    # ==================================================================

    def _llm_judge(
        self,
        query: str,
        hints: HintResult,
        semantic_result: Optional[SemanticRouterResult],
        entities: List[Entity],
    ) -> Optional[RoutingDecision]:
        try:
            context_parts = [f"User question:\n{query}"]
            context_parts.append(
                f"\nLightweight hints:\n"
                f"  sql_score={hints.sql_score}, "
                f"vector_score={hints.vector_score}, "
                f"graph_score={hints.graph_score}"
            )
            if semantic_result:
                top_routes = sorted(
                    semantic_result.all_scores.items(),
                    key=lambda x: x[1], reverse=True,
                )[:3]
                context_parts.append(
                    f"\nSemantic Router top candidates:\n"
                    + "\n".join(f"  {r}: {s:.3f}" for r, s in top_routes)
                )
            if entities:
                ent_str = ", ".join(f"{e.name}({e.type})" for e in entities)
                context_parts.append(f"\nExtracted entities: {ent_str}")

            prompt = "\n".join(context_parts)

            messages = [{"role": "user", "content": prompt}]
            response = self._bedrock.invoke(
                model_id=self._model_id,
                messages=messages,
                system=_LLM_JUDGE_SYSTEM_PROMPT,
                max_tokens=500,
                temperature=0.0,
            )

            text = self._extract_llm_text(response)
            parsed = self._parse_json(text)

            return self._validate_llm_decision(parsed, entities)

        except Exception:
            logger.warning("LLM Judge failed, falling back to rule-based", exc_info=True)
            return None

    @staticmethod
    def _extract_llm_text(response: Any) -> str:
        text = ""
        if isinstance(response, dict):
            content = response.get("output", {}).get("message", {}).get("content", [])
            for block in content:
                if isinstance(block, dict) and block.get("text"):
                    text = block["text"]
                    break
            if not text:
                text = str(response)
        else:
            text = str(response)
        return text.strip()

    @staticmethod
    def _parse_json(text: str) -> dict:
        # Try direct parse first
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Try markdown code block
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        return json.loads(text)

    @staticmethod
    def _validate_llm_decision(
        parsed: dict,
        entities: List[Entity],
    ) -> RoutingDecision:
        # Validate intent_family
        raw_family = parsed.get("intent_family", "ambiguous")
        if raw_family not in _VALID_FAMILIES:
            raw_family = "ambiguous"
        family = IntentFamily(raw_family)

        # Validate route
        raw_route = parsed.get("route", "parallel_all")
        if raw_route not in _VALID_ROUTES:
            raw_route = "parallel_all"
        route = RouteType(raw_route)

        confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.7))))

        # Parse needs
        needs_raw = parsed.get("needs", {})
        needs = Needs(
            exact_value=bool(needs_raw.get("exact_value", False)),
            semantic_context=bool(needs_raw.get("semantic_context", False)),
            relation_traversal=bool(needs_raw.get("relation_traversal", False)),
        )

        # Parse fallback
        fb_raw = parsed.get("fallback", {})
        fb_strategy = fb_raw.get("strategy", "none")
        fb_secondary = fb_raw.get("secondary_route")
        fallback = Fallback(
            strategy=fb_strategy if fb_strategy in ("none", "top2_fanout", "safe_fallback") else "none",
            secondary_route=RouteType(fb_secondary) if fb_secondary in _VALID_ROUTES else None,
        )

        # Parse entities from LLM
        llm_entities: List[Entity] = []
        for ent in parsed.get("entities", []):
            if isinstance(ent, dict) and ent.get("name"):
                llm_entities.append(Entity(
                    name=ent["name"],
                    type=ent.get("type", "product_name"),
                    value=ent.get("value", ent["name"]),
                    confidence=0.8,
                ))

        reason = parsed.get("reason", "LLM Judge decision")

        return RoutingDecision(
            intent_family=family,
            route=route,
            confidence=confidence,
            entities=llm_entities,
            needs=needs,
            fallback=fallback,
            reason=reason,
        )

    # ==================================================================
    # Rule-based fallback
    # ==================================================================

    @staticmethod
    def _rule_fallback(hints: HintResult, entities: List[Entity]) -> RoutingDecision:
        sql = hints.sql_score > 0
        vec = hints.vector_score > 0
        graph = hints.graph_score > 0
        active = sum([sql, vec, graph])

        if active == 0:
            return RoutingDecision(
                intent_family=IntentFamily.AMBIGUOUS,
                route=RouteType.CLARIFY_OR_TOP2_FANOUT,
                confidence=0.45,
                entities=list(entities),
                needs=Needs(semantic_context=True),
                fallback=Fallback(strategy="safe_fallback", secondary_route=RouteType.SQL_THEN_VECTOR),
                reason="명확한 키워드 신호 없음 → 보수적 fallback",
            )

        if sql and not vec and not graph:
            return RoutingDecision(
                intent_family=IntentFamily.STRUCTURED_FACT,
                route=RouteType.SQL_ONLY,
                confidence=0.75,
                entities=list(entities),
                needs=Needs(exact_value=True),
                reason="SQL 키워드만 감지 → RDB 질의",
            )

        if vec and not sql and not graph:
            return RoutingDecision(
                intent_family=IntentFamily.SEMANTIC_LOOKUP,
                route=RouteType.VECTOR_ONLY,
                confidence=0.75,
                entities=list(entities),
                needs=Needs(semantic_context=True),
                reason="Vector 키워드만 감지 → 문서 검색",
            )

        if graph and not sql and not vec:
            return RoutingDecision(
                intent_family=IntentFamily.RELATIONAL_REASONING,
                route=RouteType.GRAPH_ONLY,
                confidence=0.75,
                entities=list(entities),
                needs=Needs(relation_traversal=True),
                reason="Graph 키워드만 감지 → 관계 탐색",
            )

        if sql and vec and not graph:
            return RoutingDecision(
                intent_family=IntentFamily.MIXED_FACT_PLUS_CONTEXT,
                route=RouteType.SQL_THEN_VECTOR,
                confidence=0.72,
                entities=list(entities),
                needs=Needs(exact_value=True, semantic_context=True),
                fallback=Fallback(strategy="top2_fanout", secondary_route=RouteType.PARALLEL_ALL),
                reason="SQL + Vector 키워드 혼합 → RDB 후 문서 보충",
            )

        if graph and vec and not sql:
            return RoutingDecision(
                intent_family=IntentFamily.MIXED_RELATION_PLUS_CONTEXT,
                route=RouteType.GRAPH_THEN_VECTOR,
                confidence=0.72,
                entities=list(entities),
                needs=Needs(relation_traversal=True, semantic_context=True),
                fallback=Fallback(strategy="top2_fanout", secondary_route=RouteType.PARALLEL_ALL),
                reason="Graph + Vector 키워드 혼합 → 관계 탐색 후 문서 보충",
            )

        # all active or sql+graph
        return RoutingDecision(
            intent_family=IntentFamily.MIXED_FULL,
            route=RouteType.PARALLEL_ALL,
            confidence=0.68,
            entities=list(entities),
            needs=Needs(exact_value=True, semantic_context=True, relation_traversal=True),
            fallback=Fallback(strategy="top2_fanout", secondary_route=RouteType.SQL_THEN_VECTOR),
            reason="다중 키워드 신호 → 모든 소스 병렬 검색",
        )

    # ==================================================================
    # Confidence policy
    # ==================================================================

    def _apply_confidence_policy(
        self,
        decision: RoutingDecision,
        semantic_result: Optional[SemanticRouterResult],
    ) -> RoutingDecision:
        if decision.confidence >= settings.confidence_high_threshold:
            decision.fallback = Fallback(strategy="none")
        elif decision.confidence >= settings.confidence_low_threshold:
            if decision.fallback.strategy == "none":
                secondary = _SECONDARY_ROUTES.get(decision.route, RouteType.SQL_THEN_VECTOR)
                # Use semantic router's secondary if available
                if semantic_result and semantic_result.secondary_route:
                    secondary = semantic_result.secondary_route
                decision.fallback = Fallback(strategy="top2_fanout", secondary_route=secondary)
        else:
            decision.fallback = Fallback(
                strategy="safe_fallback",
                secondary_route=RouteType.SQL_THEN_VECTOR,
            )
        return decision

    # ==================================================================
    # Legacy type inference
    # ==================================================================

    @staticmethod
    def _infer_legacy_type(family: IntentFamily, hints: HintResult) -> str:
        """Map IntentFamily + hints back to a legacy etf_* type."""
        if family == IntentFamily.STRUCTURED_FACT:
            # Use hint keywords to pick the specific legacy type
            text_lower = ""  # hints don't carry the text, so we use score ratios
            if hints.sql_score > 0:
                # Check which specific SQL-related keywords dominate
                # Default to etf_fee as a safe structured_fact subtype
                return "etf_fee"
            return "etf_overview"
        if family == IntentFamily.SEMANTIC_LOOKUP:
            return "etf_strategy"
        if family == IntentFamily.RELATIONAL_REASONING:
            return "etf_strategy"
        if family == IntentFamily.MIXED_FACT_PLUS_CONTEXT:
            return "etf_overview"
        if family == IntentFamily.MIXED_RELATION_PLUS_CONTEXT:
            return "etf_strategy"
        if family == IntentFamily.MIXED_FULL:
            return "etf_comparison"
        return "etf_general"

    @staticmethod
    def _infer_complexity(decision: RoutingDecision, entities: List[Entity]) -> str:
        if decision.intent_family in (
            IntentFamily.MIXED_FULL,
            IntentFamily.MIXED_FACT_PLUS_CONTEXT,
            IntentFamily.MIXED_RELATION_PLUS_CONTEXT,
        ):
            return "complex"
        if len(entities) > 1:
            return "complex"
        return "simple"

    @staticmethod
    def _detect_domains(query: str, entities: List[Entity]) -> List[str]:
        domains: List[str] = []
        lower = query.lower()
        if any(kw in lower for kw in ["etf", "상장지수"]) or any(
            any(b.lower() in e.name.lower() for b in _ETF_BRANDS) for e in entities
        ):
            domains.append("etf")
        if any(kw in lower for kw in ["펀드", "fund"]):
            domains.append("fund")
        if any(kw in lower for kw in ["채권", "bond", "신용"]):
            domains.append("bond")
        if not domains:
            domains.append("etf")
        return domains

    # ==================================================================
    # Entity extraction (unchanged from original)
    # ==================================================================

    @staticmethod
    def _extract_entities(query: str) -> List[Entity]:
        entities: List[Entity] = []
        tokens = query.split()

        i = 0
        while i < len(tokens):
            token = tokens[i]
            matched_brand = None
            for brand in _ETF_BRANDS:
                if token.upper().startswith(brand):
                    matched_brand = brand
                    break

            if matched_brand:
                parts = [token]
                j = i + 1
                while j < len(tokens):
                    next_tok = tokens[j]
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
                name = _PARTICLES.sub("", name).strip()
                entities.append(
                    Entity(name=name, type="product_name", value=name, confidence=0.9)
                )
                i = j
            else:
                i += 1

        return entities
