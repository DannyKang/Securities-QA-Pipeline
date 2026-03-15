"""Stage 3: 3-Tier intent classification + entity extraction for securities domain."""

import json
import logging
import re
import unicodedata
from difflib import get_close_matches

from pydantic import BaseModel, field_validator

from app.clients.bedrock_client import BedrockClient
from app.config import settings
from app.models.intent import (
    INTENT_DOMAIN_MAP,
    Entity,
    EntityType,
    Intent,
    IntentType,
)

logger = logging.getLogger("graphrag.intent")

# ── Tier 1: Keyword-based classification ──

KEYWORD_MAP: dict[IntentType, list[str]] = {
    IntentType.FUND_PERFORMANCE: ["수익률", "성과", "실적", "운용실적", "기준가"],
    IntentType.FUND_FEE:         ["수수료", "보수", "총비용", "판매수수료", "환매수수료"],
    IntentType.FUND_HOLDING:     ["구성종목", "편입", "포트폴리오", "보유종목", "자산구성"],
    IntentType.FUND_RISK:        ["위험등급", "변동성", "리스크", "투자위험", "환헤지", "헤지"],
    IntentType.FUND_MANAGER:     ["운용인력", "펀드매니저", "운용역", "매니저"],
    IntentType.FUND_OVERVIEW:    ["투자전략", "상품개요", "운용목표", "투자목적"],
    IntentType.FUND_COMPARISON:  ["비교", "차이점", "어떤 펀드", "뭐가 다른"],
    IntentType.CORP_FINANCIAL:   ["재무", "매출", "영업이익", "부채비율", "자산", "차입금"],
    IntentType.CORP_CREDIT:      ["신용등급", "신용평가", "등급변경", "워치리스트", "하향", "상향"],
    IntentType.CORP_STRUCTURE:   ["자회사", "계열사", "지분", "그룹구조"],
    IntentType.CORP_INDUSTRY:    ["산업", "업종", "섹터", "산업분류"],
    IntentType.CORP_OVERVIEW:    ["기업개요", "사업내용", "회사소개"],
    IntentType.MACRO_RATE:       ["금리", "기준금리", "국고채", "금리전망"],
    IntentType.MACRO_EVENT:      ["경제이벤트", "정책변동", "금통위", "FOMC"],
    IntentType.MACRO_SPREAD:     ["스프레드", "금리차", "크레딧스프레드", "크레딧", "커브",
                                  "수익률곡선", "공사채", "시은채", "여전채", "신용스프레드"],
    IntentType.MACRO_TREND:      ["시장동향", "트렌드", "시장전망", "주간리뷰",
                                  "투자환경", "크레딧시장", "발행시장", "유통시장"],
    IntentType.MACRO_RATING_STATUS: ["등급현황", "업종별등급", "등급분포", "등급변동",
                                     "등급 변동", "등급전망", "등급 전망",
                                     "부정적", "긍정적", "등급조정", "등급 조정",
                                     "채권발행", "채권 발행", "만기동향", "만기 동향"],
}

# ── Tier 1.5: Disambiguation Rules (specificity-first order) ──
# First-match-wins: more specific (narrow context) rules come first.

DISAMBIGUATION_RULES: list[tuple[list[str], list[str], IntentType]] = [
    # [0] 2-3: "수익률" + 채권/커브 맥락 → MACRO_SPREAD (가장 구체적)
    (["수익률"], ["공사채", "커브", "국채", "회사채", "채권"], IntentType.MACRO_SPREAD),
    # [1] "금리/민평" + 회사채/등급 맥락 → MACRO_SPREAD (credit spread, not rate)
    (["금리", "민평"], ["회사채", "BBB", "AA", "A+", "등급"], IntentType.MACRO_SPREAD),
    # [2] 2-7: "섹터" + 크레딧/스프레드 맥락 → MACRO_SPREAD
    (["섹터"], ["크레딧", "스프레드", "금리차"], IntentType.MACRO_SPREAD),
    # [3] "운영/보유" + 구체적 자산 유형 맥락 → CORP_STRUCTURE
    (["운영", "보유"], ["항공기", "선박", "설비"], IntentType.CORP_STRUCTURE),
    # [4] 2-5: "자회사/통폐합" + 공공/한전 맥락 → MACRO_TREND
    (["자회사", "통폐합"], ["한전", "발전", "공공", "정부"], IntentType.MACRO_TREND),
    # [5] 2-4: "투자전략" + 시장/크레딧 맥락 → MACRO_TREND
    (["투자전략"], ["시장", "크레딧", "매크로"], IntentType.MACRO_TREND),
    # [6] 2-6: "업종/섹터" + 투자비중/펀드 맥락 → FUND_HOLDING
    (["업종", "섹터"], ["투자 비중", "투자비중", "비중", "편입", "포트폴리오", "펀드"], IntentType.FUND_HOLDING),
    # [7] 2-1: "신용등급/등급" + 업종별/섹터별 맥락 → MACRO_RATING_STATUS (가장 넓음)
    # "산업"/"기업들" 제거: 회사명에 포함된 "산업" 오매칭 방지, "기업들" 과잉 매칭 방지
    (["신용등급", "등급"], ["업종", "업종별", "섹터", "섹터별", "산업별", "방위"], IntentType.MACRO_RATING_STATUS),
]


# ── Tier 2: Cross-domain detection ──

CROSS_DOMAIN_RULES: list[tuple[set[str], list[str], IntentType]] = [
    ({"FUND_", "MACRO_"}, ["영향", "연관", "파급", "미치는", "연동", "상관관계", "파급효과", "관련", "관계"],
     IntentType.CROSS_FUND_MACRO),
    ({"CORP_", "MACRO_"}, ["영향", "연관", "파급", "미치는", "연동", "상관관계", "파급효과", "관련", "관계"],
     IntentType.CROSS_CORP_MACRO),
    ({"FUND_", "CORP_"}, ["편입", "신용등급", "투자"],
     IntentType.CROSS_FUND_CORP),
]

# Keywords that indicate MACRO_ domain presence (for entity+keyword cross-domain)
_MACRO_SIGNAL_KEYWORDS = [
    "금리", "기준금리", "국고채", "스프레드", "크레딧", "경기", "물가",
    "트렌드", "시장동향", "가계대출", "금통위", "FOMC",
]
# Keywords that indicate FUND_ domain presence
_FUND_SIGNAL_KEYWORDS = [
    "펀드", "ETF", "수익률", "수수료", "보수", "운용",
]
# Keywords that indicate CORP_ domain presence (no entity needed)
_CORP_SIGNAL_KEYWORDS = [
    "신용등급", "재무", "매출", "영업이익", "부채비율",
]
# Corp-financial focus: when these appear with fund+corp entities,
# the query is about corp financials (not cross-domain analysis)
_CORP_FINANCIAL_FOCUS = {
    "매출", "순이익", "영업이익", "EBITDA", "부채비율", "재무",
    "매출총이익", "매출액", "차입금",
}

# ── Entity extraction patterns ──

FUND_PATTERNS = [
    r"미래에셋\S+",
    r"TIGER\s*\S+",
    r"KB\S+펀드\S*",
    r"\S+인프라\s*펀드",
    r"\S+증권\s*ETF",
]

COMPANY_PATTERNS = [
    r"대한항공",
    r"삼성\S+",
    r"LG\S+",
    r"SK\S+",
    r"\S+증권",
    r"\S+은행",
    r"\S+건설",
]

PARTICLE_PATTERN = re.compile(
    r"(은|는|이|가|을|를|의|에|에서|으로|과|와|도|만|까지)$"
)

# ── Pydantic schema for LLM response validation ──

_VALID_INTENT_VALUES = [e.value for e in IntentType]


class LLMIntentResponse(BaseModel):
    intent_type: str
    confidence: float = 0.7
    entities: list[dict] = []

    @field_validator("intent_type")
    @classmethod
    def validate_intent_type(cls, v: str) -> str:
        if v in _VALID_INTENT_VALUES:
            return v
        matches = get_close_matches(v, _VALID_INTENT_VALUES, n=1, cutoff=0.5)
        if matches:
            logger.warning("LLM returned '%s', fuzzy-matched to '%s'", v, matches[0])
            return matches[0]
        raise ValueError(f"Unknown intent: {v}")


# ── LLM prompts ──

LLM_SYSTEM_PROMPT = (
    "당신은 증권 도메인 질의 의도 분류 전문가입니다. "
    "사용자 질의의 의도를 정확히 분류하고, 핵심 개체를 추출하세요. "
    "반드시 유효한 JSON만 출력하세요."
)

LLM_CLASSIFY_PROMPT = """사용자 질의를 분석하여 의도를 분류하세요.

의도 유형:
- fund_performance: 펀드 수익률, 성과
- fund_fee: 수수료, 보수
- fund_holding: 구성종목, 포트폴리오
- fund_risk: 위험등급, 변동성
- fund_manager: 운용인력, 펀드매니저
- fund_overview: 펀드 상품 개요
- fund_comparison: 펀드 비교
- corp_financial: 재무제표, 매출
- corp_credit: 신용등급, 등급변경
- corp_structure: 자회사, 그룹구조
- corp_industry: 산업, 업종
- corp_overview: 기업 개요
- macro_rate: 금리, 국고채
- macro_event: 경제 이벤트, 정책
- macro_spread: 스프레드, 금리차
- macro_trend: 시장 동향
- macro_rating_status: 등급 현황, 업종별 등급 변동, 섹터별 채권 발행/만기
- cross_fund_macro: 매크로→펀드 영향
- cross_corp_macro: 매크로→기업 영향
- cross_fund_corp: 펀드↔기업 관계
- general_inquiry: 위에 해당하지 않는 일반 질의

예시:
질의: "인디아인프라 펀드 수수료가 어떻게 되나요?"
출력: {{"intent_type": "fund_fee", "confidence": 0.92, "entities": [{{"name": "인디아인프라", "type": "fund_name", "value": "인디아인프라"}}]}}

질의: "대한항공 영업이익은 얼마야?"
출력: {{"intent_type": "corp_financial", "confidence": 0.95, "entities": [{{"name": "대한항공", "type": "company_name", "value": "대한항공"}}]}}

질의: "이번 주 크레딧 시장 동향은?"
출력: {{"intent_type": "macro_trend", "confidence": 0.90, "entities": []}}

질의: {query}

JSON만 출력:"""

_DOMAIN_DEFAULT_INTENT: dict[str, IntentType] = {
    "FUND_": IntentType.FUND_OVERVIEW,
    "CORP_": IntentType.CORP_OVERVIEW,
    "MACRO_": IntentType.MACRO_TREND,
}


class IntentClassifier:

    def __init__(self, bedrock: BedrockClient | None = None) -> None:
        self._bedrock = bedrock

    async def classify(
        self, query: str, query_vector: list[float] | None = None,
    ) -> Intent:
        entities = self._extract_entities(query)
        has_company_entity = any(e.type == EntityType.COMPANY_NAME for e in entities)

        # Tier 1: Keyword match
        intent_type, confidence = self._keyword_match(query)

        # Entity-aware priority: company entity + MACRO_ result → check CORP_ alternative
        if has_company_entity and intent_type and intent_type.value.startswith("macro_"):
            corp_alt = self._best_corp_keyword_match(query)
            if corp_alt:
                intent_type, confidence = corp_alt

        # Tier 1.5: Disambiguation (override keyword result if ambiguous context)
        if intent_type:
            intent_type = self._disambiguate(query, intent_type, has_company_entity)

        # Tier 2: Cross-domain detection (runs even without keyword match, using entities)
        cross_intent = self._check_cross_domain(query, entities)
        if cross_intent:
            intent_type = cross_intent
            confidence = max(confidence, 0.85)

        if intent_type and confidence >= settings.intent_confidence_threshold:
            return self._build_intent(intent_type, confidence, entities)

        # Tier 3: LLM fallback (always returns an Intent, never None)
        return await self._llm_classify(query, entities)

    def _keyword_match(self, query: str) -> tuple[IntentType | None, float]:
        scores: dict[IntentType, float] = {}
        for intent_type, keywords in KEYWORD_MAP.items():
            matches = sum(1 for kw in keywords if kw in query)
            if matches > 0:
                score = min(0.9 + matches * 0.02, 1.0)
                scores[intent_type] = score
        if not scores:
            return None, 0.0
        best = max(scores, key=lambda k: scores[k])
        return best, scores[best]

    def _best_corp_keyword_match(self, query: str) -> tuple[IntentType, float] | None:
        """Find the best CORP_ keyword match as alternative to MACRO_ result."""
        scores: dict[IntentType, float] = {}
        for intent_type, keywords in KEYWORD_MAP.items():
            if not intent_type.value.startswith("corp_"):
                continue
            matches = sum(1 for kw in keywords if kw in query)
            if matches > 0:
                score = min(0.9 + matches * 0.02, 1.0)
                scores[intent_type] = score
        if not scores:
            return None
        best = max(scores, key=lambda k: scores[k])
        return best, scores[best]

    @staticmethod
    def _assess_complexity(intent_type: IntentType, is_cross: bool) -> str:
        if is_cross:
            return "complex"
        if intent_type in (
            IntentType.FUND_COMPARISON, IntentType.MACRO_RATING_STATUS,
            IntentType.FUND_RISK, IntentType.CORP_CREDIT,
        ):
            return "complex"
        return "simple"

    def _disambiguate(
        self, query: str, primary_intent: IntentType,
        has_company_entity: bool = False,
    ) -> IntentType:
        """Resolve ambiguity when a query matches multiple intent keywords.
        Uses first-match-wins with specificity-first ordering.
        When a company entity is present, skip rules that resolve to MACRO_ intents."""
        for group_a, group_b, resolved_intent in DISAMBIGUATION_RULES:
            # Entity guard: company entity present → don't override to MACRO_
            if has_company_entity and resolved_intent.value.startswith("macro_"):
                continue
            has_a = any(kw in query for kw in group_a)
            has_b = any(kw in query for kw in group_b)
            if has_a and has_b:
                return resolved_intent
        return primary_intent

    def _check_cross_domain(
        self, query: str, entities: list[Entity] | None = None,
    ) -> IntentType | None:
        """Detect cross-domain queries using entity types + keyword signals.
        Requires unique domains >= 2 to trigger."""
        detected_domains: set[str] = set()

        # Entity-based domain detection (most reliable)
        if entities:
            for e in entities:
                if e.type == EntityType.FUND_NAME:
                    detected_domains.add("FUND_")
                elif e.type == EntityType.COMPANY_NAME:
                    detected_domains.add("CORP_")

        # Keyword-based domain signals (macro, fund, corp if no entity for that domain)
        if any(kw in query for kw in _MACRO_SIGNAL_KEYWORDS):
            detected_domains.add("MACRO_")
        if "FUND_" not in detected_domains and any(kw in query for kw in _FUND_SIGNAL_KEYWORDS):
            detected_domains.add("FUND_")
        if "CORP_" not in detected_domains and any(kw in query for kw in _CORP_SIGNAL_KEYWORDS):
            detected_domains.add("CORP_")

        # Must have 2+ unique domains for cross-domain
        if len(detected_domains) < 2:
            return None

        for domain_combo, trigger_keywords, result_intent in CROSS_DOMAIN_RULES:
            if domain_combo.issubset(detected_domains):
                if any(kw in query for kw in trigger_keywords):
                    # Guard: if query focuses on corp financials, don't override to cross_fund_corp
                    if result_intent == IntentType.CROSS_FUND_CORP:
                        if any(kw in query for kw in _CORP_FINANCIAL_FOCUS):
                            return None
                    return result_intent
        return None

    def _extract_entities(self, query: str) -> list[Entity]:
        entities: list[Entity] = []
        seen: set[str] = set()
        fund_spans: list[tuple[int, int]] = []

        # Phase 1: Extract fund entities and track their spans
        for pattern in FUND_PATTERNS:
            for match in re.finditer(pattern, query):
                name = self._clean_entity(match.group())
                if name and name not in seen:
                    seen.add(name)
                    fund_spans.append((match.start(), match.end()))
                    entities.append(Entity(
                        name=match.group(), type=EntityType.FUND_NAME, value=name,
                    ))

        # Phase 2: Extract company entities, skipping overlaps with fund spans
        for pattern in COMPANY_PATTERNS:
            for match in re.finditer(pattern, query):
                # Skip if this match overlaps with any fund entity span
                if any(fs <= match.start() < fe or fs < match.end() <= fe
                       for fs, fe in fund_spans):
                    continue
                name = self._clean_entity(match.group())
                if name and name not in seen:
                    seen.add(name)
                    entities.append(Entity(
                        name=match.group(), type=EntityType.COMPANY_NAME, value=name,
                    ))

        return entities

    def _clean_entity(self, raw: str) -> str:
        cleaned = PARTICLE_PATTERN.sub("", raw.strip())
        return unicodedata.normalize("NFC", cleaned)

    def _build_intent(
        self, intent_type: IntentType, confidence: float, entities: list[Entity],
    ) -> Intent:
        domains = INTENT_DOMAIN_MAP.get(intent_type, [])
        is_cross = len(domains) > 1
        complexity = self._assess_complexity(intent_type, is_cross)
        return Intent(
            type=intent_type, confidence=confidence, domains=domains,
            entities=entities, complexity=complexity, is_cross_domain=is_cross,
        )

    async def _llm_classify(
        self, query: str, entities: list[Entity],
    ) -> Intent:
        if not self._bedrock:
            return self._default_intent(entities)

        prompt = LLM_CLASSIFY_PROMPT.format(query=query)
        try:
            result = await self._bedrock.invoke_with_retry(
                settings.bedrock_sonnet_model_id,
                {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 512,
                    "system": LLM_SYSTEM_PROMPT,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            raw_text = result["content"][0]["text"]
            data = self._extract_json(raw_text)
            if data is None:
                logger.warning("LLM returned non-JSON, falling back to GENERAL_INQUIRY")
                return self._domain_fallback(entities) or self._default_intent(entities)

            try:
                validated = LLMIntentResponse(**data)
                intent_type = IntentType(validated.intent_type)
                return self._build_intent(intent_type, validated.confidence, entities)
            except (ValueError, KeyError):
                logger.warning("LLM returned invalid intent, falling back")
                return self._domain_fallback(entities) or self._default_intent(entities)

        except Exception as e:
            logger.warning("LLM classification failed: %s", e)
            return self._default_intent(entities)

    def _default_intent(self, entities: list[Entity]) -> Intent:
        """Build a safe default GENERAL_INQUIRY intent."""
        return self._build_intent(IntentType.GENERAL_INQUIRY, 0.3, entities)

    def _domain_fallback(self, entities: list[Entity]) -> Intent | None:
        if not entities:
            return None
        entity = entities[0]
        if entity.type == EntityType.FUND_NAME:
            domain = "FUND_"
        elif entity.type == EntityType.COMPANY_NAME:
            domain = "CORP_"
        else:
            domain = "MACRO_"
        default_intent = _DOMAIN_DEFAULT_INTENT.get(domain)
        if default_intent:
            return self._build_intent(default_intent, 0.4, entities)
        return None

    def _extract_json(self, text: str) -> dict | None:
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        code_block = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
        if code_block:
            try:
                return json.loads(code_block.group(1).strip())
            except json.JSONDecodeError:
                pass
        brace_match = re.search(r"\{[^{}]*\}", text)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass
        return None
