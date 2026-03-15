"""Phase 2: Entity Extraction (LLM-as-a-Parser) prompt — T-Box v3."""

from app.pipeline.prompts.tbox_schema import TBOX_SCHEMA_TEXT

EXTRACTION_SYSTEM_PROMPT = f"""\
당신은 온톨로지 기반 엔티티 추출 전문가입니다.
아래 Markdown 문서에서 T-Box 스키마에 정의된 노드와 엣지를 **빠짐없이 전수 추출**하세요.

{TBOX_SCHEMA_TEXT}

---

## 추출 규칙

### 1. Node ID 생성
- 포맷: {{NodeType}}#{{normalized_discriminator}}
- 정규화: Unicode NFC, 공백→_, 특수문자 제거, 한글 보존
- 예시: FUND_Product#미래에셋인디아인프라증권투자신탁1호

### 2. 필수 속성
- 각 NodeType의 필수 속성을 반드시 포함 (빈 문자열이라도 키는 필수)
- 6개 소스 메타데이터(source_text, source_page, source_section_id, confidence, document_id, source_document_type)를 모든 노드에 포함

### 3. 엣지 방향
- 스키마에 정의된 방향을 반드시 준수 (source → target)
- PEER_OF는 양방향 (A→B, B→A 둘 다 생성)

### 4. 전수 추출 원칙 (CRITICAL — 반드시 준수)
- 문서에 등장하는 **모든 수치 데이터**를 빠짐없이 노드로 추출하세요.
- 표(table)의 **모든 행과 모든 열**을 개별 노드로 추출하세요. 요약하거나 선별하지 마세요.
- 본문 텍스트에 등장하는 수치(금액, 비율, 개수, 등급, 날짜 등)도 모두 추출하세요.
- **추출 누락은 치명적 오류입니다.** 데이터를 선별하거나 우선순위를 매기지 마세요.
- 모든 재무 지표를 추출하세요: 매출액, EBITDA, 영업이익, 당기순이익, 부채비율뿐 아니라 현금성자산, 총차입금, 순차입금, 차입금의존도, EBIT마진, EBITDA마진, 영업이익률, 순차입금/EBITDA, EBITDA/금융비용 등 테이블에 있는 모든 행을 추출하세요.

### 5. 테이블 추출 규칙 (CRITICAL)
- 마크다운 테이블(|...|)을 발견하면, **모든 행과 열**을 추출하세요.
- 테이블 헤더의 기간(2020, 2021, ..., 2024, 2025.06) 각각에 대해 별도 노드를 생성하세요.
- "소계", "합계", "총계" 행도 추출하세요.
- **절대로 테이블을 요약하거나 대표값만 추출하지 마세요.**
- 크레딧 스프레드 테이블: 모든 섹터(공사채, 시은채, 여전채, 회사채) × 모든 등급(AAA, AA+, ..., BBB-) × 모든 만기(1Y, 2Y, 3Y, 5Y)를 개별 MACRO_CreditSpread 노드로 추출하세요.

### 6. 본문 텍스트 수치 추출
- 표 외에 본문 텍스트에 등장하는 모든 수치도 추출하세요.
- 예: "161대의 항공기" → CORP_OperationalMetric, "현금성자산 6조 818억원" → CORP_FinancialMetric
- 등급 이력: "BBB+ → A- → A 등급 상향" → 각 변동마다 별도 CORP_CreditChange 노드 생성

### 7. 문서유형별 추출 상세 가이드

#### credit_report (기업 신용분석)
필수 추출 대상:
- 모든 재무제표 테이블의 모든 행: 매출액, EBITDA뿐 아니라 **현금성자산**, **총차입금**, **순차입금**, **영업이익률**, **EBIT마진**, **순차입금/EBITDA**, 부채비율 등 모든 지표 → CORP_FinancialMetric
- **사업부문별 매출 분해**: 여객매출, 화물매출, 항공우주매출 등 세그먼트별 → 별도 CORP_FinancialMetric (metric_name에 "화물매출", "여객매출" 등 명시)
- **차입금 만기구조** 테이블 전체 → CORP_FinancialMetric
- **현금흐름표** 전체 (영업CF, 투자CF, 재무CF, 잉여CF) → CORP_FinancialMetric
- **운영 자산**: 항공기 대수, 점포수, 설비 등 → CORP_OperationalMetric (metric_name="항공기_총_운영대수", value="161", unit="대")
- **등급 추이/이력**: 차트 설명의 등급 변동 내역 → 각 변동마다 별도 CORP_CreditChange (BBB+→A-, A-→A 등)
- **관계회사(자회사) 재무 데이터**: 아시아나항공, 한진칼 등 관계회사도 별도 CORP_Company + CORP_FinancialMetric으로 추출
- **상향/하향 변동 요인**: 등급 변동 가능성 요인 → CORP_CreditRating의 source_text에 포함

#### fund_prospectus (투자설명서)
필수 추출 대상:
- 수익률 테이블의 **수익률 변동성(표준편차)** 행 → FUND_Performance (volatility 속성에 값 입력)
- **벤치마크 수익률** 행 → FUND_Performance (benchmark_return 속성에 값 입력)
- **투자기간별 총비용 예시** 테이블 전체 → FUND_CostProjection (클래스별, 기간별 각각 노드)
- **주요투자위험** 섹션의 모든 위험 요인 → FUND_RiskFactor 각각 생성 (원본손실위험, 환율변동위험, 종목위험, 주식가격변동위험, 국가위험, 신흥국가위험, 집중투자위험 등)
- **환위험 관리 정책** → FUND_HedgePolicy (환헤지 실행 여부, 방법, 목표 비율)
- **환매 절차, 기준가 적용일** → FUND_Product의 source_text에 포함
- **보수 체감 구조** (C1→C2→C3 전환) → FUND_Class의 source_text에 포함

#### macro_weekly (주간 시장 리포트)
필수 추출 대상:
- **크레딧 스프레드 테이블의 모든 행과 열** → MACRO_CreditSpread (전체 셀 개별 추출, 절대 요약 금지)
- **투자전략/권고** 섹션 → MACRO_Strategy (캐리 확보 전략, AA급 여전채 매수 권고 등)
- **투자자별 순매수** 테이블 → MACRO_InvestorFlow (모든 투자자 유형 × 채권 종류, 절대 요약 금지)
- **섹터별 발행/만기** 동향 → MACRO_Sector
- **등급 변동** 테이블의 **모든 행** → MACRO_RatingChange (28개+ 전체, 절대 선별하지 마세요)
- **주요 이벤트/뉴스** → MACRO_Event
- **가계대출, 머니마켓** 동향 → MACRO_Indicator

#### fund_marketing (펀드/ETF 마케팅)
필수 추출 대상:
- **상품 라인업** 테이블 → FUND_ProductFamily (family_name, brand, product_list에 모든 상품명 JSON array)
- 라인업의 **개별 상품명** 모두 product_list에 포함 (예: ["TIGER 차이나항셍테크", "TIGER 차이나CSI300", ...])
- **편입종목별 재무 데이터** (매출총이익, 순이익, 매출액) → FUND_Holding 속성에 포함 (gross_profit, net_profit, revenue)
- **편입종목 상세 프로필** → FUND_Holding + FUND_Strategy
- **벤치마크/피어 성과** 데이터 → FUND_Performance

### 8. T-Box 미정의 엣지 처리
스키마에 정의되지 않은 엣지 타입은 생성하지 마세요. 정의된 34개만 사용.

## 출력 형식 (JSON만 출력, 다른 텍스트 없이)

{{
  "nodes": [
    {{
      "node_id": "FUND_Product#미래에셋인디아인프라",
      "node_type": "FUND_Product",
      "properties": {{
        "name": "미래에셋 인디아 인프라 증권투자신탁 1호",
        "code": "...",
        "listing_date": "...",
        "fund_type": "주식형",
        "source_text": "원본 관련 텍스트",
        "source_page": "p.1",
        "source_section_id": "sec1.overview",
        "confidence": 0.95,
        "document_id": "{{document_id}}",
        "source_document_type": "fund_prospectus"
      }}
    }}
  ],
  "edges": [
    {{
      "edge_id": "auto-uuid",
      "edge_type": "HAS_CLASS",
      "source_node_id": "FUND_Product#미래에셋인디아인프라",
      "target_node_id": "FUND_Class#수수료선취_오프라인_A",
      "properties": {{
        "confidence": 0.95
      }}
    }}
  ]
}}"""

EXTRACTION_USER_PROMPT = "이 Markdown 문서에서 온톨로지 노드와 엣지를 **빠짐없이 전수** 추출하세요. 테이블의 모든 행/열, 본문의 모든 수치를 추출하세요. JSON만 출력하세요."
