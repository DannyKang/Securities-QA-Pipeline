"""T-Box v3 Schema text for prompt injection into Phase 2 extraction."""

TBOX_SCHEMA_TEXT = """\
# T-Box v3 온톨로지 스키마 (Securities Domain)

## 노드 타입 (30개)

### FUND_ 도메인 (14개)
- FUND_Product: 펀드/ETF 상품 (name, code, listing_date, fund_type)
- FUND_Class: 수수료 클래스 (class_name, sales_channel, fee_structure_type)
- FUND_Fee: 수수료 항목 (fee_type, rate, unit)
- FUND_Risk: 투자위험등급 (grade, label, risk_factor_summary)
- FUND_Benchmark: 벤치마크 지수 (index_name, index_provider, benchmark_type)
- FUND_Strategy: 투자전략 (strategy_summary, strategy_detail)
- FUND_Holding: 편입 종목 (company_name, weight, category, gross_profit, net_profit, revenue, financial_period)
- FUND_Performance: 수익률 (period, return_rate, period_start, period_end, volatility, benchmark_return)
- FUND_Manager: 운용 전문인력 (manager_name, birth_year, title, fund_count, aum, experience_years)
- FUND_Classification: 펀드 분류 (investment_type, structure, opening_type, addition_type)
- FUND_RiskFactor: 개별 투자위험 요인 (risk_name, risk_category, risk_description)
- FUND_CostProjection: 투자기간별 총비용 예시 (class_name, investment_amount, period_1y, period_3y, period_5y, period_10y, unit)
- FUND_HedgePolicy: 환위험 관리 정책 (hedge_status, hedge_method, target_ratio, description)
- FUND_ProductFamily: 상품 라인업/패밀리 (family_name, brand, product_list, product_count)

### CORP_ 도메인 (7개)
- CORP_Company: 기업 (name, description, established_year)
- CORP_Industry: 산업 (industry_name)
- CORP_CreditRating: 신용등급 (target, grade, outlook, rating_agency, evaluation_date)
- CORP_CreditChange: 등급 변동 (change_type, grade_before, grade_after, outlook_before, outlook_after, change_date, rating_agency)
- CORP_FinancialMetric: 재무 지표 (metric_name, value, unit, period, period_type, fiscal_basis)
- CORP_Subsidiary: 자회사 (subsidiary_name, ownership_pct, acquisition_date)
- CORP_OperationalMetric: 비재무 운영 지표 (metric_name, value, unit, as_of_date, breakdown)

### MACRO_ 도메인 (9개)
- MACRO_Indicator: 거시 지표 (indicator_name, current_value, unit, as_of_date)
- MACRO_Trend: 추세 (direction, magnitude, period)
- MACRO_Event: 이벤트 (event_name, event_date, event_category)
- MACRO_CreditSpread: 크레딧 스프레드 (sector, grade, maturity, spread_bp, yield_pct, weekly_change_bp, as_of_date)
- MACRO_Sector: 섹터 (sector_name, issuance_volume, maturity_volume, net_issuance)
- MACRO_RatingChange: 등급 변동 (company_name, change_type, grade_before, grade_after, rating_agency, change_date)
- MACRO_WeeklyReport: 주간 리포트 (report_title, date_range, authors)
- MACRO_Strategy: 투자전략/권고 (strategy_name, recommendation, target_instruments, rationale, risk_context)
- MACRO_InvestorFlow: 투자자별 순매수/매도 (investor_type, instrument_type, net_amount, unit, as_of_date)

## 엣지 타입 (34개) — (소스 → 타겟)

### FUND_ 도메인 내 (13개)
- HAS_CLASS: FUND_Product → FUND_Class
- HAS_FEE: FUND_Class → FUND_Fee
- HAS_RISK: FUND_Product → FUND_Risk
- TRACKS_INDEX: FUND_Product → FUND_Benchmark
- HAS_STRATEGY: FUND_Product → FUND_Strategy
- HAS_HOLDING: FUND_Product → FUND_Holding
- HAS_PERFORMANCE: FUND_Class → FUND_Performance
- MANAGED_BY: FUND_Product → FUND_Manager
- HAS_CLASSIFICATION: FUND_Product → FUND_Classification
- HAS_RISK_FACTOR: FUND_Product → FUND_RiskFactor
- HAS_COST_PROJECTION: FUND_Class → FUND_CostProjection
- HAS_HEDGE_POLICY: FUND_Product → FUND_HedgePolicy
- BELONGS_TO_FAMILY: FUND_Product → FUND_ProductFamily

### CORP_ 도메인 내 (7개)
- BELONGS_TO: CORP_Company → CORP_Industry
- HAS_RATING: CORP_Company → CORP_CreditRating
- HAS_CREDIT_CHANGE: CORP_Company → CORP_CreditChange
- HAS_METRIC: CORP_Company → CORP_FinancialMetric
- HAS_SUBSIDIARY: CORP_Company → CORP_Subsidiary
- PEER_OF: CORP_Company ↔ CORP_Company (양방향)
- HAS_OPERATIONAL_METRIC: CORP_Company → CORP_OperationalMetric

### MACRO_ 도메인 내 (8개)
- SHOWS_TREND: MACRO_Indicator → MACRO_Trend
- TRIGGERS: MACRO_Event → MACRO_Trend
- HAS_SPREAD: MACRO_Sector → MACRO_CreditSpread
- CONTAINS_RATING_CHANGE: MACRO_WeeklyReport → MACRO_RatingChange
- PUBLISHED_IN: MACRO_Indicator/MACRO_Event → MACRO_WeeklyReport
- RECOMMENDS_STRATEGY: MACRO_WeeklyReport → MACRO_Strategy
- HAS_INVESTOR_FLOW: MACRO_WeeklyReport → MACRO_InvestorFlow

### 교차 도메인 브릿지 (6개)
- REFERS_TO: FUND_Holding → CORP_Company
- IMPACTS: MACRO_Trend → CORP_Industry
- MENTIONS: MACRO_WeeklyReport → CORP_Company
- CORRESPONDS_TO: MACRO_RatingChange → CORP_CreditChange
- MAPPED_TO: CORP_Industry → MACRO_Sector
- SUBSIDIARY_HELD_BY: CORP_Subsidiary → FUND_Holding

## Node ID 생성 규칙
- 포맷: {NodeType}#{normalized_discriminator}
- 공백 → underscore(_)
- 특수문자(괄호, 슬래시) → 제거
- 한글 → 그대로 보존 (UTF-8)
- Unicode NFC 정규화 적용
- 충돌 시 _2, _3 숫자 접미사

## 공통 소스 메타데이터 (모든 노드 필수)
- source_text: 원본 문서 관련 텍스트
- source_page: "p.1" 또는 "p.10-12"
- source_section_id: "sec3.fee_structure"
- confidence: 0.0~1.0
- document_id: 문서 식별자
- source_document_type: DocumentType 값"""
