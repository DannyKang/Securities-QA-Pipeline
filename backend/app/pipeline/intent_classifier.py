"""Stage 3 – Intent classification + data-source routing.

Two-tier strategy:
  1. Fast keyword matching for common patterns
  2. LLM fallback via Bedrock for ambiguous/unmatched queries
"""

from __future__ import annotations

import json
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

# Valid intent types for LLM response validation
_VALID_INTENTS = set(_INTENT_KEYWORDS.keys())

# --- ETF brand prefixes for entity extraction ---
_ETF_BRANDS = [
    "TIGER", "KODEX", "KBSTAR", "ARIRANG", "HANARO", "SOL", "ACE",
    "KOSEF", "TIMEFOLIO", "WOORI", "PLUS", "BNK",
]

# Korean particle removal (조사 제거)
_PARTICLES = re.compile(r"(의|를|을|이|가|은|는|에|에서|으로|로|와|과|도|만|까지|부터|에게|한테)$")

# --- LLM system prompt for intent classification ---
_INTENT_SYSTEM_PROMPT = """당신은 증권 상품 질의를 분석하는 의도 분류 전문가입니다.
사용자 질의를 분석하여 의도(intent)와 관련 엔티티를 추출하세요.

## 의도 유형
- etf_fee: 수수료, 보수, 비용 관련 질의
- etf_performance: 수익률, 성과 관련 질의
- etf_nav: 기준가, NAV, 순자산 관련 질의
- etf_distribution: 배당, 분배금 관련 질의
- etf_holdings: 보유종목, 구성종목, 포트폴리오 관련 질의
- etf_overview: 상품 개요, 정보, 소개 관련 질의
- etf_comparison: 상품 비교 관련 질의
- etf_risk: 리스크, 위험, 변동성 관련 질의
- etf_strategy: 운용전략, 투자전략, 섹터 관련 질의
- etf_general: 위 카테고리에 해당하지 않는 일반 질의

## 복잡도
- simple: 단일 상품, 단일 의도
- complex: 복수 상품 비교, 복합 질의

## 응답 형식
반드시 아래 JSON 형식으로만 응답하세요. 다른 텍스트는 포함하지 마세요.
```json
{
  "intent_type": "etf_fee",
  "confidence": 0.9,
  "entities": [
    {"name": "TIGER 미국S&P500", "type": "product_name"}
  ],
  "complexity": "simple",
  "is_cross_domain": false,
  "reasoning": "수수료 관련 키워드가 포함된 질의"
}
```"""


class IntentClassifier:
    """Two-tier intent classifier: keyword matching + LLM fallback."""

    def __init__(self, bedrock_client: Any = None, model_id: str = "") -> None:
        self._bedrock = bedrock_client
        self._model_id = model_id

    def classify(self, query: str, expanded_query: str = "") -> Intent:
        text = expanded_query or query
        lower = text.lower()

        # 1. Keyword matching (fast path)
        intent_type, best_confidence = self._keyword_classify(lower)

        # 2. LLM fallback if keyword matching is weak
        llm_used = False
        if best_confidence < 0.5 and self._bedrock and self._bedrock.available:
            llm_result = self._llm_classify(query)
            if llm_result:
                intent_type = llm_result["intent_type"]
                best_confidence = llm_result["confidence"]
                llm_used = True
                logger.info(
                    "LLM intent classification: type=%s, confidence=%.2f",
                    intent_type, best_confidence,
                )

        # 3. Entity extraction
        entities = self._extract_entities(query)

        # Merge LLM-extracted entities if available
        if llm_used and llm_result and llm_result.get("entities"):
            existing_names = {e.name for e in entities}
            for ent in llm_result["entities"]:
                if ent["name"] not in existing_names:
                    entities.append(
                        Entity(
                            name=ent["name"],
                            type=ent.get("type", "product_name"),
                            value=ent["name"],
                            confidence=0.8,
                        )
                    )

        # 4. Complexity / cross-domain
        is_comparison = intent_type == "etf_comparison"
        is_cross_domain = llm_result.get("is_cross_domain", False) if llm_used and llm_result else False
        complexity = llm_result.get("complexity", "simple") if llm_used and llm_result else (
            "complex" if is_comparison or len(entities) > 1 else "simple"
        )

        return Intent(
            type=intent_type,
            confidence=best_confidence if best_confidence > 0 else 0.3,
            original_query=query,
            domains=["etf"],
            entities=entities,
            complexity=complexity,
            is_cross_domain=is_cross_domain,
            retrieval_plan=_INTENT_TO_PLAN.get(intent_type, RetrievalPlan.HYBRID),
        )

    # ------------------------------------------------------------------
    # Keyword-based classification
    # ------------------------------------------------------------------

    @staticmethod
    def _keyword_classify(lower: str) -> tuple[str, float]:
        """Classify intent by keyword matching. Returns (intent_type, confidence)."""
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
        return intent_type, best_confidence

    # ------------------------------------------------------------------
    # LLM-based classification (fallback)
    # ------------------------------------------------------------------

    def _llm_classify(self, query: str) -> dict[str, Any] | None:
        """Use Bedrock LLM to classify intent when keyword matching fails."""
        try:
            messages = [{"role": "user", "content": f"다음 질의를 분석해 주세요:\n\n{query}"}]
            response = self._bedrock.invoke(
                model_id=self._model_id,
                messages=messages,
                system=_INTENT_SYSTEM_PROMPT,
                max_tokens=500,
                temperature=0.0,
            )

            # Extract text content from Bedrock response
            text = ""
            if isinstance(response, dict):
                content = response.get("output", {}).get("message", {}).get("content", [])
                for block in content:
                    if isinstance(block, dict) and block.get("text"):
                        text = block["text"]
                        break
                if not text:
                    text = str(response)

            # Parse JSON from response (handle markdown code blocks)
            text = text.strip()
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()

            parsed = json.loads(text)

            # Validate intent type
            intent_type = parsed.get("intent_type", "etf_general")
            if intent_type not in _VALID_INTENTS:
                intent_type = "etf_general"

            confidence = float(parsed.get("confidence", 0.7))
            entities = parsed.get("entities", [])

            # Validate entities structure
            validated_entities = []
            for ent in entities:
                if isinstance(ent, dict) and ent.get("name"):
                    validated_entities.append({
                        "name": ent["name"],
                        "type": ent.get("type", "product_name"),
                    })

            return {
                "intent_type": intent_type,
                "confidence": confidence,
                "entities": validated_entities,
                "complexity": parsed.get("complexity", "simple"),
                "is_cross_domain": parsed.get("is_cross_domain", False),
                "reasoning": parsed.get("reasoning", ""),
            }

        except Exception:
            logger.warning("LLM intent classification failed, using keyword fallback", exc_info=True)
            return None

    # ------------------------------------------------------------------
    # Entity extraction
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
