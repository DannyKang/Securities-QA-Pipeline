"""TDD tests for core/intent_classifier.py — Tier 1/2/3 + entity extraction."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.intent_classifier import IntentClassifier
from app.models.intent import EntityType, Intent, IntentType


# ═══════════════════════════════════════════════════════════════════
# Phase 0: GENERAL_INQUIRY IntentType
# ═══════════════════════════════════════════════════════════════════

class TestPhase0GeneralInquiry:

    def test_general_inquiry_intent_type_exists(self):
        """GENERAL_INQUIRY enum이 IntentType에 존재해야 한다."""
        assert hasattr(IntentType, "GENERAL_INQUIRY")
        assert IntentType.GENERAL_INQUIRY.value == "general_inquiry"

    @pytest.mark.asyncio
    async def test_ultimate_fallback_returns_general_inquiry(self):
        """키워드·엔터티 모두 없는 쿼리 → GENERAL_INQUIRY (not FUND_OVERVIEW)."""
        ic = IntentClassifier()
        intent = await ic.classify("안녕하세요 반갑습니다")
        assert intent.type == IntentType.GENERAL_INQUIRY


# ═══════════════════════════════════════════════════════════════════
# Phase 1: 키워드 어휘 확장 + 신뢰도 기준선 상향
# ═══════════════════════════════════════════════════════════════════

class TestPhase1KeywordExpansion:

    @pytest.mark.asyncio
    async def test_macro_rating_with_grade_change_keywords(self):
        """'방위산업 기업들의 신용등급 변동 상황' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("방위산업 기업들의 신용등급 변동 상황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_macro_rating_with_outlook_keywords(self):
        """'신용등급 전망이 부정적으로 변한 기업' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("신용등급 전망이 부정적으로 변한 기업들은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_macro_rating_with_sector_bond_issuance(self):
        """'섹터별 채권 발행과 만기 동향' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 채권 발행과 만기 동향은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_macro_spread_with_credit_curve(self):
        """'공사채 AAA 수익률 커브' → macro_spread."""
        ic = IntentClassifier()
        intent = await ic.classify("공사채 AAA 수익률 커브를 알려줘")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_macro_spread_with_sector_credit(self):
        """'섹터별 크레딧 스프레드 변동' → macro_spread."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 크레딧 스프레드 변동은 어떤가요?")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_macro_trend_with_market_strategy(self):
        """'크레딧 시장 투자전략' → macro_trend."""
        ic = IntentClassifier()
        intent = await ic.classify("현재 크레딧 시장 투자전략을 알려줘")
        assert intent.type == IntentType.MACRO_TREND

    @pytest.mark.asyncio
    async def test_keyword_confidence_base_is_0_9(self):
        """단일 키워드 매칭 시 신뢰도 0.9 이상."""
        ic = IntentClassifier()
        intent = await ic.classify("수수료 알려줘")
        assert intent.confidence >= 0.9


# ═══════════════════════════════════════════════════════════════════
# Phase 2: Disambiguation Rules
# ═══════════════════════════════════════════════════════════════════

class TestPhase2Disambiguation:

    @pytest.mark.asyncio
    async def test_disambiguate_credit_with_sector_context(self):
        """2-1: '방위산업 기업들의 신용등급 변동' → macro_rating_status (not corp_credit)."""
        ic = IntentClassifier()
        intent = await ic.classify("방위산업 관련 기업들의 최근 신용등급 변동 상황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_disambiguate_grade_downgrade(self):
        """2-2: '등급이 실제로 하향된 기업' → corp_credit (하향은 CORP_CREDIT 키워드)."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 등급이 실제로 하향된 기업은?")
        assert intent.type == IntentType.CORP_CREDIT

    @pytest.mark.asyncio
    async def test_disambiguate_yield_with_bond_context(self):
        """2-3: '공사채 AAA 수익률 커브' → macro_spread (not fund_performance)."""
        ic = IntentClassifier()
        intent = await ic.classify("공사채 AAA 수익률 커브를 알려줘")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_disambiguate_strategy_with_market_context(self):
        """2-4: '크레딧 시장 투자전략' → macro_trend (not fund_overview)."""
        ic = IntentClassifier()
        intent = await ic.classify("현재 크레딧 시장 투자전략을 알려줘")
        assert intent.type == IntentType.MACRO_TREND

    @pytest.mark.asyncio
    async def test_disambiguate_subsidiary_with_public_context(self):
        """2-5: '한전 발전자회사 통폐합' → macro_trend (not corp_structure)."""
        ic = IntentClassifier()
        intent = await ic.classify("한전 발전자회사 통폐합 소식은?")
        assert intent.type == IntentType.MACRO_TREND

    @pytest.mark.asyncio
    async def test_disambiguate_sector_with_fund_context(self):
        """2-6: '인디아인프라 펀드의 업종별 투자 비중' → fund_holding (not corp_industry)."""
        ic = IntentClassifier()
        intent = await ic.classify("인디아인프라 펀드의 업종별 투자 비중을 알려줘")
        assert intent.type == IntentType.FUND_HOLDING

    @pytest.mark.asyncio
    async def test_disambiguate_sector_with_credit_context(self):
        """2-7: '섹터별 크레딧 스프레드 변동' → macro_spread (not corp_industry)."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 크레딧 스프레드 변동은 어떤가요?")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_disambiguate_applied_after_keyword_match(self):
        """2-8: keyword가 corp_credit 반환해도 disambiguation이 macro_rating_status로 override."""
        ic = IntentClassifier()
        # "신용등급" → CORP_CREDIT keyword, but "업종별" context → disambiguation overrides
        intent = await ic.classify("업종별 신용등급 현황을 알려줘")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_disambiguate_specificity_order_sector_credit_vs_fund(self):
        """2-9a: '섹터별 크레딧 투자 비중' → macro_spread 우선 (2-7 > 2-6)."""
        ic = IntentClassifier()
        intent = await ic.classify("섹터별 크레딧 투자 비중은?")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_disambiguate_specificity_order_grade_sector_change(self):
        """2-9b: '업종별 등급 하향 현황' → macro_rating_status (2-2 applies)."""
        ic = IntentClassifier()
        intent = await ic.classify("업종별 등급 하향 현황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS


class TestTier1KeywordMatch:
    """Behavior 5-1: 키워드 기반 분류."""

    @pytest.mark.asyncio
    async def test_fund_fee_classified(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType
        ic = IntentClassifier()
        intent = await ic.classify("수수료 알려줘")
        assert intent.type == IntentType.FUND_FEE

    @pytest.mark.asyncio
    async def test_corp_credit_classified(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType
        ic = IntentClassifier()
        intent = await ic.classify("신용등급 변경")
        assert intent.type == IntentType.CORP_CREDIT

    @pytest.mark.asyncio
    async def test_macro_rate_classified(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType
        ic = IntentClassifier()
        intent = await ic.classify("기준금리 전망")
        assert intent.type == IntentType.MACRO_RATE

    @pytest.mark.asyncio
    async def test_single_domain_intent(self):
        from app.core.intent_classifier import IntentClassifier
        ic = IntentClassifier()
        intent = await ic.classify("수수료 알려줘")
        assert intent.domains == ["FUND_"]
        assert intent.is_cross_domain is False


# ═══════════════════════════════════════════════════════════════════
# Phase 3: Cross-domain 탐지 개선
# ═══════════════════════════════════════════════════════════════════

class TestPhase3CrossDomain:

    @pytest.mark.asyncio
    async def test_cross_corp_macro_ebitda_spread(self):
        """3-1a: EBITDA + 크레딧 스프레드 → cross_corp_macro."""
        ic = IntentClassifier()
        intent = await ic.classify(
            "대한항공의 2024년 EBITDA와 이번 주 크레딧 시장에서 항공운송업 관련 스프레드 변동은?"
        )
        assert intent.type == IntentType.CROSS_CORP_MACRO

    @pytest.mark.asyncio
    async def test_cross_corp_macro_economy_impact(self):
        """3-1b: '국내 경기 부진이 대한항공에 미치는 영향' → cross_corp_macro."""
        ic = IntentClassifier()
        intent = await ic.classify("국내 경기 부진이 대한항공에 미치는 영향은?")
        assert intent.type == IntentType.CROSS_CORP_MACRO

    @pytest.mark.asyncio
    async def test_cross_fund_macro_loan_trend(self):
        """3-1c: '가계대출 감소 트렌드가 펀드 시장에 영향' → cross_fund_macro."""
        ic = IntentClassifier()
        intent = await ic.classify("가계대출 감소 트렌드가 펀드 시장에 어떤 영향을 줄까?")
        assert intent.type == IntentType.CROSS_FUND_MACRO

    @pytest.mark.asyncio
    async def test_cross_domain_entity_plus_macro_keywords(self):
        """3-2: 기업명 엔터티 + 매크로 키워드 → cross_corp_macro."""
        ic = IntentClassifier()
        intent = await ic.classify("대한항공과 금리 인상의 관계는?")
        assert intent.type == IntentType.CROSS_CORP_MACRO

    @pytest.mark.asyncio
    async def test_same_domain_multi_entity_not_cross_domain(self):
        """3-3a: 동일 도메인 다중 엔터티 → cross-domain 아님."""
        ic = IntentClassifier()
        intent = await ic.classify("대한항공과 삼성전자의 신용등급 비교")
        # CORP_ + CORP_ → NOT cross-domain
        assert intent.type != IntentType.CROSS_CORP_MACRO
        assert intent.type != IntentType.CROSS_FUND_CORP

    @pytest.mark.asyncio
    async def test_same_domain_multi_fund_not_cross_domain(self):
        """3-3b: 다중 펀드 엔터티 → fund_comparison (not cross-domain)."""
        ic = IntentClassifier()
        intent = await ic.classify("TIGER 차이나 ETF와 인디아인프라 펀드 비교")
        assert intent.is_cross_domain is False


class TestTier2CrossDomain:
    """Behavior 5-2: 크로스 도메인 탐지."""

    @pytest.mark.asyncio
    async def test_cross_fund_macro_detected(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType
        ic = IntentClassifier()
        intent = await ic.classify("금리 인상이 펀드 수익률에 미치는 영향")
        assert intent.type == IntentType.CROSS_FUND_MACRO
        assert intent.is_cross_domain is True

    @pytest.mark.asyncio
    async def test_cross_domain_has_two_domains(self):
        from app.core.intent_classifier import IntentClassifier
        ic = IntentClassifier()
        intent = await ic.classify("금리 인상이 펀드 수익률에 미치는 영향")
        assert len(intent.domains) == 2


class TestEntityExtraction:
    """Behavior 5-3: 펀드명/기업명 + 조사 제거."""

    @pytest.mark.asyncio
    async def test_fund_name_extracted(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import EntityType
        ic = IntentClassifier()
        intent = await ic.classify("미래에셋인디아인프라의 수수료")
        fund_entities = [e for e in intent.entities if e.type == EntityType.FUND_NAME]
        assert len(fund_entities) >= 1
        assert "미래에셋인디아인프라" in fund_entities[0].value

    @pytest.mark.asyncio
    async def test_company_name_extracted(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import EntityType
        ic = IntentClassifier()
        intent = await ic.classify("대한항공 신용등급")
        corp_entities = [e for e in intent.entities if e.type == EntityType.COMPANY_NAME]
        assert len(corp_entities) >= 1
        assert "대한항공" in corp_entities[0].value

    @pytest.mark.asyncio
    async def test_particle_removed(self):
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import EntityType
        ic = IntentClassifier()
        intent = await ic.classify("미래에셋인디아인프라의 수수료")
        fund_entities = [e for e in intent.entities if e.type == EntityType.FUND_NAME]
        # "의" particle should be removed
        assert not fund_entities[0].value.endswith("의")


# ═══════════════════════════════════════════════════════════════════
# Phase 6: Complexity 평가 개선
# ═══════════════════════════════════════════════════════════════════

class TestPhase6Complexity:

    @pytest.mark.asyncio
    async def test_cross_domain_is_complex(self):
        """cross_* intent → complexity = 'complex'."""
        ic = IntentClassifier()
        intent = await ic.classify("금리 인상이 펀드 수익률에 미치는 영향")
        assert intent.complexity == "complex"

    @pytest.mark.asyncio
    async def test_comparison_is_complex(self):
        """fund_comparison → complexity = 'complex' (not 'comparison')."""
        ic = IntentClassifier()
        intent = await ic.classify("두 펀드의 차이점이 뭐야?")
        assert intent.complexity == "complex"

    @pytest.mark.asyncio
    async def test_simple_query_is_simple(self):
        """단순 조회 → complexity = 'simple'."""
        ic = IntentClassifier()
        intent = await ic.classify("수수료 알려줘")
        assert intent.complexity == "simple"


# ═══════════════════════════════════════════════════════════════════
# Phase 7: LLM Fallback 프롬프트 강화
# ═══════════════════════════════════════════════════════════════════

class TestPhase7LLMPrompt:

    def test_llm_prompt_contains_few_shot_examples(self):
        """LLM_CLASSIFY_PROMPT에 최소 3개 입출력 예시 포함."""
        from app.core.intent_classifier import LLM_CLASSIFY_PROMPT
        # Check for few-shot example markers
        assert "예시 1" in LLM_CLASSIFY_PROMPT or "예시:" in LLM_CLASSIFY_PROMPT or "Example" in LLM_CLASSIFY_PROMPT

    @pytest.mark.asyncio
    async def test_llm_failure_returns_general_inquiry(self):
        """LLM 호출 실패 → GENERAL_INQUIRY (not None)."""
        mock_bedrock = MagicMock()
        mock_bedrock.invoke_with_retry = AsyncMock(side_effect=Exception("Connection error"))
        ic = IntentClassifier(bedrock=mock_bedrock)
        # No keyword match + LLM fails → should return GENERAL_INQUIRY
        intent = await ic.classify("이해할 수 없는 질문입니다")
        assert intent.type == IntentType.GENERAL_INQUIRY

    @pytest.mark.asyncio
    async def test_llm_invalid_json_returns_general_inquiry(self):
        """LLM이 비정상 JSON 반환 → GENERAL_INQUIRY."""
        mock_bedrock = MagicMock()
        mock_bedrock.invoke_with_retry = AsyncMock(return_value={
            "content": [{"text": "이것은 JSON이 아닙니다."}]
        })
        ic = IntentClassifier(bedrock=mock_bedrock)
        intent = await ic.classify("이해할 수 없는 질문입니다")
        assert intent.type == IntentType.GENERAL_INQUIRY

    @pytest.mark.asyncio
    async def test_llm_unknown_intent_type_returns_general_inquiry(self):
        """LLM이 존재하지 않는 intent_type 반환 → GENERAL_INQUIRY."""
        mock_bedrock = MagicMock()
        mock_bedrock.invoke_with_retry = AsyncMock(return_value={
            "content": [{"text": json.dumps({
                "intent_type": "completely_unknown_type",
                "confidence": 0.9,
                "entities": [],
            })}]
        })
        ic = IntentClassifier(bedrock=mock_bedrock)
        intent = await ic.classify("이해할 수 없는 질문입니다")
        assert intent.type == IntentType.GENERAL_INQUIRY


# ═══════════════════════════════════════════════════════════════════
# Phase 8: 통합 테스트 — 실패 시나리오 재현
# ═══════════════════════════════════════════════════════════════════

class TestPhase8FailedScenarios:
    """평가에서 실패한 14건의 Intent 분류 시나리오 재현."""

    @pytest.mark.asyncio
    async def test_scenario_N01_sector_credit_rating(self):
        """N01: '방위산업 관련 기업들의 최근 신용등급 변동' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("방위산업 관련 기업들의 최근 신용등급 변동 상황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_scenario_N02_negative_outlook(self):
        """N02: '신용등급 전망이 부정적으로 변한 기업들은?' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 신용등급 전망이 부정적으로 변한 기업들은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_scenario_N03_sector_bond_issuance(self):
        """N03: '이번 주 섹터별 채권 발행과 만기 동향은?' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 채권 발행과 만기 동향은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_scenario_H06_actual_downgrade(self):
        """H06: '최근 등급이 실제로 하향된 기업은?' → corp_credit."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 등급이 실제로 하향된 기업은?")
        assert intent.type == IntentType.CORP_CREDIT

    @pytest.mark.asyncio
    async def test_scenario_L03_bond_yield_curve(self):
        """L03: '공사채 AAA 수익률 커브를 알려줘' → macro_spread."""
        ic = IntentClassifier()
        intent = await ic.classify("공사채 AAA 수익률 커브를 알려줘")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_scenario_L04_sector_credit_spread(self):
        """L04: '이번 주 섹터별 크레딧 스프레드 변동은 어떤가요?' → macro_spread."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 크레딧 스프레드 변동은 어떤가요?")
        assert intent.type == IntentType.MACRO_SPREAD

    @pytest.mark.asyncio
    async def test_scenario_M02_credit_market_strategy(self):
        """M02: '현재 크레딧 시장 투자전략을 알려줘' → macro_trend."""
        ic = IntentClassifier()
        intent = await ic.classify("현재 크레딧 시장 투자전략을 알려줘")
        assert intent.type == IntentType.MACRO_TREND

    @pytest.mark.asyncio
    async def test_scenario_M03_public_subsidiary_merger(self):
        """M03: '한전 발전자회사 통폐합 소식은?' → macro_trend."""
        ic = IntentClassifier()
        intent = await ic.classify("한전 발전자회사 통폐합 소식은?")
        assert intent.type == IntentType.MACRO_TREND

    @pytest.mark.asyncio
    async def test_scenario_C04_fund_sector_allocation(self):
        """C04: '인디아인프라 펀드의 업종별 투자 비중을 알려줘' → fund_holding."""
        ic = IntentClassifier()
        intent = await ic.classify("인디아인프라 펀드의 업종별 투자 비중을 알려줘")
        assert intent.type == IntentType.FUND_HOLDING

    @pytest.mark.asyncio
    async def test_scenario_O01_ebitda_and_spread(self):
        """O01: '대한항공의 EBITDA와 크레딧 시장 스프레드 변동' → cross_corp_macro."""
        ic = IntentClassifier()
        intent = await ic.classify(
            "대한항공의 2024년 EBITDA와 이번 주 크레딧 시장에서 항공운송업 관련 스프레드 변동은?"
        )
        assert intent.type == IntentType.CROSS_CORP_MACRO

    @pytest.mark.asyncio
    async def test_scenario_O02_economy_impact_on_corp(self):
        """O02: '국내 경기 부진이 대한항공에 미치는 영향은?' → cross_corp_macro."""
        ic = IntentClassifier()
        intent = await ic.classify("국내 경기 부진이 대한항공에 미치는 영향은?")
        assert intent.type == IntentType.CROSS_CORP_MACRO

    @pytest.mark.asyncio
    async def test_scenario_O04_loan_trend_fund_impact(self):
        """O04: '가계대출 감소 트렌드가 펀드 시장에 어떤 영향을 줄까?' → cross_fund_macro."""
        ic = IntentClassifier()
        intent = await ic.classify("가계대출 감소 트렌드가 펀드 시장에 어떤 영향을 줄까?")
        assert intent.type == IntentType.CROSS_FUND_MACRO


# ═══════════════════════════════════════════════════════════════════
# Phase 9: Entity-Aware Intent Resolution
# ═══════════════════════════════════════════════════════════════════

class TestPhase9EntityAwareResolution:
    """Entity 인식 기반 intent 분류 개선."""

    # ── 9-1: Entity span 겹침 방지 ──

    @pytest.mark.asyncio
    async def test_entity_no_double_match_fund_contains_company_name(self):
        """C01: 'TIGER 차이나증권 ETF에 편입된 종목' → fund_holding (not cross_fund_corp).
        '차이나증권'이 FUND 패턴 매칭 범위 안에 있으면 COMPANY로 중복 매칭하지 않는다."""
        ic = IntentClassifier()
        intent = await ic.classify("TIGER 차이나증권 ETF에 편입된 종목과 비중을 알려줘")
        assert intent.type == IntentType.FUND_HOLDING

    @pytest.mark.asyncio
    async def test_entity_fund_overlap_no_company_entity(self):
        """TIGER 차이나증권 ETF 쿼리에서 COMPANY_NAME 엔터티가 추출되면 안 된다."""
        ic = IntentClassifier()
        intent = await ic.classify("TIGER 차이나증권 ETF에 편입된 종목과 비중을 알려줘")
        company_entities = [e for e in intent.entities if e.type == EntityType.COMPANY_NAME]
        assert len(company_entities) == 0

    # ── 9-2: 펀드 패턴 개선 (space tolerance) ──

    @pytest.mark.asyncio
    async def test_entity_fund_pattern_with_space_before_etf(self):
        """F06: '차이나증권 ETF와 인디아인프라 펀드' → 둘 다 FUND_NAME."""
        ic = IntentClassifier()
        intent = await ic.classify("차이나증권 ETF와 인디아인프라 펀드의 편입 종목 수 차이는?")
        fund_entities = [e for e in intent.entities if e.type == EntityType.FUND_NAME]
        assert len(fund_entities) >= 2

    @pytest.mark.asyncio
    async def test_f06_classified_as_fund_domain(self):
        """F06: 두 펀드 비교 쿼리 → cross_fund_corp이 아님."""
        ic = IntentClassifier()
        intent = await ic.classify("차이나증권 ETF와 인디아인프라 펀드의 편입 종목 수 차이는?")
        assert intent.type != IntentType.CROSS_FUND_CORP

    # ── 9-3: "만기" 키워드 제거 ──

    @pytest.mark.asyncio
    async def test_loan_maturity_classified_as_corp_financial(self):
        """G08: '대한항공의 차입금 만기구조' → corp_financial (not macro_rating_status)."""
        ic = IntentClassifier()
        intent = await ic.classify("대한항공의 차입금 만기구조를 알려줘")
        assert intent.type == IntentType.CORP_FINANCIAL

    # ── 9-4: "하향/상향" CORP_CREDIT로 이동 ──

    @pytest.mark.asyncio
    async def test_downgraded_company_classified_as_corp_credit(self):
        """H06: '최근 등급이 실제로 하향된 기업은?' → corp_credit."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 등급이 실제로 하향된 기업은?")
        assert intent.type == IntentType.CORP_CREDIT

    @pytest.mark.asyncio
    async def test_upgraded_company_classified_as_corp_credit(self):
        """'등급이 상향된 기업 목록' → corp_credit."""
        ic = IntentClassifier()
        intent = await ic.classify("등급이 상향된 기업 목록을 알려줘")
        assert intent.type == IntentType.CORP_CREDIT

    # ── 9-5: Disambiguation rule 2-1 축소 ──

    @pytest.mark.asyncio
    async def test_company_name_with_industry_suffix_not_macro(self):
        """H05: '한국항공우주산업의 신용등급 전망' → corp_credit (not macro_rating_status).
        회사명에 포함된 '산업'이 disambiguation rule을 트리거하면 안 된다."""
        ic = IntentClassifier()
        intent = await ic.classify("한국항공우주산업의 신용등급 전망이 어떻게 변경됐어?")
        assert intent.type == IntentType.CORP_CREDIT

    @pytest.mark.asyncio
    async def test_credit_change_companies_classified_as_corp_credit(self):
        """H04: '최근 3개월 내 신용등급이 변동된 기업들' → corp_credit."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 3개월 내 신용등급이 변동된 기업들을 알려줘")
        assert intent.type == IntentType.CORP_CREDIT

    # ── 9-6: Entity-aware disambiguation guard ──

    @pytest.mark.asyncio
    async def test_company_entity_prevents_macro_disambiguation(self):
        """H02: '대한항공 신용등급의 상향/하향 변동 요인' → corp_credit.
        기업 엔터티가 있으면 MACRO_ disambiguation을 건너뛴다."""
        ic = IntentClassifier()
        intent = await ic.classify("대한항공 신용등급의 상향/하향 변동 요인은 뭐야?")
        assert intent.type == IntentType.CORP_CREDIT

    # ── 9-7: N-scenario 회귀 방지 ──

    @pytest.mark.asyncio
    async def test_regression_n01_still_macro(self):
        """N01: '방위산업 관련 기업들의 신용등급 변동' → macro_rating_status (회귀 방지)."""
        ic = IntentClassifier()
        intent = await ic.classify("방위산업 관련 기업들의 최근 신용등급 변동 상황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_regression_n02_still_macro(self):
        """N02: '신용등급 전망이 부정적으로 변한 기업들은?' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("최근 신용등급 전망이 부정적으로 변한 기업들은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_regression_n03_still_macro(self):
        """N03: '이번 주 섹터별 채권 발행과 만기 동향은?' → macro_rating_status."""
        ic = IntentClassifier()
        intent = await ic.classify("이번 주 섹터별 채권 발행과 만기 동향은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS

    @pytest.mark.asyncio
    async def test_regression_sector_disambiguation_still_works(self):
        """'업종별 등급 하향 현황' → macro_rating_status (disambiguation rule 유지)."""
        ic = IntentClassifier()
        intent = await ic.classify("업종별 등급 하향 현황은?")
        assert intent.type == IntentType.MACRO_RATING_STATUS


class TestTier3LLMFallback:
    """Behavior 5-4: LLM fallback + Pydantic schema enforcement + fuzzy matching."""

    @pytest.mark.asyncio
    async def test_fuzzy_matching_unknown_intent(self):
        """LLM returns invalid intent → fuzzy match to closest valid one."""
        from app.core.intent_classifier import LLMIntentResponse
        # "fund_fees" (typo) should fuzzy match to "fund_fee"
        resp = LLMIntentResponse(intent_type="fund_fees", confidence=0.8)
        assert resp.intent_type == "fund_fee"

    @pytest.mark.asyncio
    async def test_valid_intent_passes_through(self):
        from app.core.intent_classifier import LLMIntentResponse
        resp = LLMIntentResponse(intent_type="corp_credit", confidence=0.9)
        assert resp.intent_type == "corp_credit"

    @pytest.mark.asyncio
    async def test_completely_invalid_intent_raises(self):
        from app.core.intent_classifier import LLMIntentResponse
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            LLMIntentResponse(intent_type="totally_bogus_xyz", confidence=0.5)

    @pytest.mark.asyncio
    async def test_domain_fallback_with_fund_entity(self):
        """When LLM fails, fallback to domain-default based on entity."""
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType

        # Mock bedrock to return invalid JSON
        mock_bedrock = MagicMock()
        mock_bedrock.invoke_with_retry = AsyncMock(return_value={
            "content": [{"text": "not json at all"}]
        })

        ic = IntentClassifier(bedrock=mock_bedrock)
        # Query with fund entity but unresolvable intent
        intent = await ic.classify("미래에셋인디아인프라 뭔가 알려줘")
        # Should fallback to FUND_OVERVIEW (domain default)
        assert intent.type == IntentType.FUND_OVERVIEW

    @pytest.mark.asyncio
    async def test_llm_valid_response_parsed(self):
        """LLM returns valid JSON → parsed correctly."""
        from app.core.intent_classifier import IntentClassifier
        from app.models.intent import IntentType

        mock_bedrock = MagicMock()
        mock_bedrock.invoke_with_retry = AsyncMock(return_value={
            "content": [{"text": json.dumps({
                "intent_type": "macro_spread",
                "confidence": 0.88,
                "entities": [],
            })}]
        })

        ic = IntentClassifier(bedrock=mock_bedrock)
        intent = await ic.classify("아무거나 질문")
        assert intent.type == IntentType.MACRO_SPREAD
        assert intent.confidence == 0.88
