# Securities Multi-Agent Ontology GraphRAG System
## Technical Architecture Report

**Project**: ontology-sec (Securities GraphRAG EBA MVP)
**Date**: 2026-03-05
**Version**: v3 (T-Box v3 Schema + Pipeline Optimization)
**Status**: Production (EKS Deployed, 90.1% Accuracy)

---

## 1. System Overview

### 1.1 Purpose

한국 증권 도메인(펀드, 기업 신용, 매크로 시장)에 특화된 **지식 그래프 기반 RAG(Retrieval-Augmented Generation)** 시스템이다. 6개의 증권 PDF 문서를 자동으로 온톨로지 기반 지식 그래프로 변환하고, 사용자의 자연어 질문에 대해 그래프 순회 + 벡터 검색을 결합한 하이브리드 검색으로 정확한 답변을 생성한다.

**핵심 차별점**:
- **Ontology-First 접근**: T-Box(30 노드타입, 34 엣지타입) 스키마를 먼저 정의하고, LLM을 파서로 활용해 문서에서 구조화된 지식을 추출
- **Multi-Agent 아키텍처**: 펀드/기업/매크로 3개 도메인별 전문 에이전트가 협업하여 크로스 도메인 질문도 처리
- **Graph + Vector 하이브리드 검색**: Neptune 그래프 순회(관계 기반)와 OpenSearch 벡터 검색(의미 기반)을 결합
- **10단계 실시간 파이프라인**: 질문부터 답변까지 모든 처리 단계를 SSE(Server-Sent Events)로 프론트엔드에 실시간 스트리밍

### 1.2 System Metrics

| Metric | Value |
|--------|-------|
| 지식 그래프 규모 | 813 노드, 521 엣지 |
| 온톨로지 스키마 | 30 노드타입, 34 엣지타입 (3 도메인) |
| 원본 문서 | 6건 (펀드 투자설명서, 기업 신용보고서, 매크로 주간 보고서, ETF 마케팅) |
| 의도 분류 정확도 | 100% (91/91) |
| 벡터 검색 정확도 | 100% (91/91) |
| 템플릿 라우팅 정확도 | 100% (91/91) |
| 서브그래프 검색 정확도 | 100% (91/91) |
| 답변 생성 정확도 | 90.1% (82/91) |
| 전체 E2E 정확도 | 90.1% (82/91) |
| 평균 응답 시간 | 8.8초 (답변 생성 LLM이 90% 차지) |

### 1.3 High-Level Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                         USER INTERFACE                            │
│              Next.js 15 + React 19 + Cytoscape.js                │
│        (Chat Panel, Knowledge Graph, Pipeline Explorer)           │
└────────────────────────────┬─────────────────────────────────────┘
                             │ SSE (Server-Sent Events)
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                      QUERY PROCESSING API                         │
│                     FastAPI (Python 3.12)                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────────────┐  │
│  │ Security │→│ Intent   │→│ Hybrid   │→│ Multi-Agent        │  │
│  │ Gateway  │ │ Classify │ │ Search   │ │ Orchestrator       │  │
│  └──────────┘ └──────────┘ └──────────┘ │ ┌────┐┌────┐┌────┐│  │
│                                          │ │Fund││Corp││Mcro││  │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ │ └────┘└────┘└────┘│  │
│  │ Answer   │←│ Subgraph │←│ Template │←│                    │  │
│  │ Generate │ │ Pruning  │ │ Router   │ └────────────────────┘  │
│  └──────────┘ └──────────┘ └──────────┘                          │
└────────┬──────────────┬──────────────┬───────────────────────────┘
         │              │              │
    ┌────▼────┐   ┌─────▼─────┐  ┌────▼────┐
    │ Neptune │   │ OpenSearch │  │ Bedrock │
    │ (Graph) │   │ Serverless│  │  (LLM)  │
    │ 813 V   │   │ 813 docs  │  │ Sonnet  │
    │ 521 E   │   │ 1024-D    │  │ Opus    │
    └─────────┘   └───────────┘  └─────────┘
```

---

## 2. Data Pipeline: 문서 → 지식 그래프

### 2.1 파이프라인 개요

6개의 증권 PDF 문서를 자동으로 온톨로지 기반 지식 그래프로 변환하는 6단계 파이프라인이다.

```
PDF (S3)
  │
  ▼ Phase 0: Document Classification (Claude Opus, multimodal)
  │  → 4개 문서 유형 분류 (fund_prospectus, credit_report, macro_weekly, fund_marketing)
  │
  ▼ Phase 1: PDF → Markdown Conversion (Claude Opus, streaming)
  │  → 문서 유형별 전문 프롬프트로 마크다운 변환
  │
  ▼ Phase 1.5: Quality Validation (Claude Opus, multimodal)
  │  → 페이지 커버리지, 표 완전성, 수치 정확도 검증 (LOW→재변환, MEDIUM→재시도)
  │
  ▼ Phase 2: Entity Extraction — LLM-as-Parser (Claude Opus, streaming)
  │  → T-Box 스키마 기반 구조화된 노드/엣지 JSON 추출
  │
  ▼ Phase 2.5: Cross-Document Entity Resolution (Deterministic)
  │  → 노드 중복제거 + 6종 크로스도메인 브릿지 엣지 자동 생성
  │
  ├─▼ Phase 3: Neptune Graph Loading (Gremlin Upsert)
  │  → 813개 노드, 521개 엣지를 그래프 DB에 적재
  │
  └─▼ Phase 4: OpenSearch Indexing (Titan V2 Embedding + Nori)
     → 813개 문서를 1024차원 벡터 + 한국어 형태소 분석 인덱싱
```

### 2.2 Phase 0: Document Classification

| 항목 | 내용 |
|------|------|
| LLM | Claude Opus 4.6 (multimodal — PDF 직접 입력) |
| 출력 | `ClassificationResult` (document_type, confidence) |
| 문서 유형 | `fund_prospectus`, `credit_report`, `macro_weekly`, `fund_marketing` |
| 신뢰도 임계치 | 0.7 (미달 시 재분류) |
| 체크포인트 | `s3://{parsed_bucket}/{doc_id}/classification.json` |

### 2.3 Phase 1: PDF → Markdown Conversion

각 문서 유형별 전문 프롬프트를 사용하여 PDF를 마크다운으로 변환한다.

| 문서 유형 | 프롬프트 파일 | 추출 초점 |
|-----------|--------------|----------|
| `fund_prospectus` | `prompt_a_prospectus.py` | 펀드 구조, 수수료 체계, 위험 등급 |
| `credit_report` | `prompt_b_credit.py` | 재무 지표, 신용 등급, 부채 구조 |
| `macro_weekly` | `prompt_c_macro.py` | 시장 동향, 크레딧 스프레드, 투자 전략 |
| `fund_marketing` | `prompt_d_marketing.py` | 상품 라인업, 편입 종목, 벤치마크 성과 |

### 2.4 Phase 2: Entity Extraction (LLM-as-Parser)

핵심 혁신 포인트: LLM을 구조화된 데이터 파서로 활용한다. T-Box 온톨로지 스키마를 프롬프트에 주입하고, 마크다운 문서에서 스키마에 맞는 노드와 엣지를 JSON으로 추출한다.

**추출 규칙 (11개)**:

1. **Node ID 정규화**: `{NodeType}#{normalized_discriminator}` (Unicode NFC, 공백→언더스코어, 특수문자 제거)
2. **필수 메타데이터**: 모든 노드에 `source_text`, `source_page`, `source_section_id`, `confidence`, `document_id`, `source_document_type` 포함
3. **엣지 방향 검증**: `EDGE_DEFINITIONS`에 정의된 source→target 방향 엄격 준수
4. **전수 추출 원칙**: 표의 모든 행과 열을 추출 (요약/선택 금지)
5. **본문 수치 추출**: 서술 문장 내 수치도 별도 노드로 추출 (예: "161대의 항공기" → `CORP_OperationalMetric`)
6. **크레딧 스프레드 테이블**: 섹터 × 등급 × 만기 모든 조합을 개별 `MACRO_CreditSpread` 노드로 추출
7. **등급 변경 이력**: 각 변경 이벤트를 별도 `CORP_CreditChange` 노드로 추출
8. **관계회사 재무**: 자회사/관계사의 재무 데이터도 별도 `CORP_Company` + `CORP_FinancialMetric`으로 추출
9. **리스크 요인 상세**: "주요투자위험" 섹션의 모든 위험 요인을 개별 `FUND_RiskFactor` 노드로 추출
10. **비용 추정 테이블**: 클래스별 × 기간별 비용 추정을 `FUND_CostProjection`으로 추출
11. **Master Node 할당**: 그래프 순회를 통해 각 노드의 최상위 마스터 노드 자동 할당

### 2.5 Phase 2.5: Cross-Document Entity Resolution

6개 문서에서 추출된 노드/엣지를 결합하고 크로스 도메인 관계를 자동 생성한다.

**브릿지 엣지 자동 생성 규칙**:

| 브릿지 엣지 | 소스 → 타겟 | 매칭 로직 |
|------------|------------|----------|
| `REFERS_TO` | FUND_Holding → CORP_Company | company_name 정확 매칭 + Levenshtein 거리 ≤ 2 |
| `MENTIONS` | MACRO_WeeklyReport → CORP_Company | source_text 내 회사명 포함 여부 |
| `MAPPED_TO` | CORP_Industry → MACRO_Sector | 하드코딩된 `INDUSTRY_SECTOR_MAP` (12개 매핑) |
| `CORRESPONDS_TO` | MACRO_RatingChange → CORP_CreditChange | 동일 회사 + 동일 날짜 |
| `IMPACTS` | MACRO_Trend → CORP_Industry | (Phase 2에서 직접 추출) |
| `SUBSIDIARY_HELD_BY` | CORP_Subsidiary → FUND_Holding | (Phase 2에서 직접 추출) |

---

## 3. Knowledge Graph Ontology (T-Box v3)

### 3.1 Schema Summary

```
T-Box v3: 30 NodeTypes × 34 EdgeTypes × 3 Domains
├── FUND Domain:  14 NodeTypes, 13 EdgeTypes (펀드/ETF 상품 구조)
├── CORP Domain:   7 NodeTypes,  7 EdgeTypes (기업 재무/신용)
├── MACRO Domain:  9 NodeTypes,  8 EdgeTypes (매크로 시장/동향)
└── Cross-Domain:                6 EdgeTypes (도메인 간 브릿지)
```

### 3.2 FUND Domain (14 Node Types)

펀드 상품의 구조, 수수료, 성과, 위험, 전략을 모델링한다.

```
                    ┌─────────────────┐
                    │  FUND_Product   │ ← 펀드/ETF 상품 (Master Node)
                    │  name, code,    │
                    │  fund_type      │
                    └───────┬─────────┘
           ┌────────────────┼────────────────────────────────────┐
           │                │                │                    │
    ┌──────▼──────┐  ┌──────▼──────┐  ┌──────▼──────┐   ┌───────▼────────┐
    │ FUND_Class  │  │ FUND_Risk   │  │FUND_Strategy│   │FUND_Benchmark  │
    │ class_name  │  │ grade,label │  │strategy_    │   │index_name      │
    │ sales_chan  │  └─────────────┘  │summary      │   │benchmark_type  │
    └──────┬──────┘                   └─────────────┘   └────────────────┘
     ┌─────┼──────────┐
     │     │          │
┌────▼──┐┌─▼──────┐┌──▼────────────┐
│FUND_  ││FUND_   ││FUND_Cost      │
│Fee    ││Perform ││Projection     │
│rate   ││return  ││period_1y~10y  │
└───────┘└────────┘└───────────────┘

+ FUND_Holding (편입 종목), FUND_Manager (운용자), FUND_Classification (분류)
+ FUND_RiskFactor (위험 요인 상세), FUND_HedgePolicy (환헤지 정책)
+ FUND_ProductFamily (상품 라인업)
```

### 3.3 CORP Domain (7 Node Types)

기업의 재무 구조, 신용 등급, 사업 구조를 모델링한다.

```
                    ┌─────────────────┐
                    │ CORP_Company    │ ← 기업 (Master Node)
                    │ name, desc,     │
                    │ established_yr  │
                    └───────┬─────────┘
         ┌──────────────────┼────────────────────┐
         │                  │                    │
  ┌──────▼──────┐   ┌──────▼──────────┐  ┌──────▼──────────┐
  │CORP_Industry│   │CORP_CreditRating│  │CORP_Financial   │
  │industry_name│   │grade, outlook   │  │Metric           │
  └─────────────┘   │rating_agency    │  │metric_name,value│
                    └─────────────────┘  └─────────────────┘
  + CORP_CreditChange (등급 변경 이력), CORP_Subsidiary (자회사)
  + CORP_OperationalMetric (운영 지표: 항공기 수, 매장 수 등)
  + PEER_OF (동종 기업 간 양방향 관계)
```

### 3.4 MACRO Domain (9 Node Types)

매크로 경제 지표, 시장 동향, 크레딧 스프레드를 모델링한다.

```
         ┌─────────────────────┐
         │ MACRO_WeeklyReport  │ ← 주간 보고서
         │ report_title,       │
         │ date_range, authors │
         └───────┬─────────────┘
    ┌────────────┼──────────────────────────┐
    │            │                          │
┌───▼──────┐ ┌──▼──────────┐  ┌────────────▼─────────┐
│MACRO_    │ │MACRO_Rating │  │MACRO_Strategy        │
│Investor  │ │Change       │  │recommendation,       │
│Flow      │ │grade_before │  │target_instruments    │
└──────────┘ │grade_after  │  └──────────────────────┘
             └─────────────┘

┌──────────────┐   ┌──────────────┐   ┌──────────────┐
│MACRO_        │   │MACRO_Sector  │──→│MACRO_Credit  │
│Indicator     │──→│sector_name   │   │Spread        │
│current_value │   │issuance_vol  │   │spread_bp     │
└──────┬───────┘   └──────────────┘   │yield_pct     │
       │                              └──────────────┘
┌──────▼───────┐   ┌──────────────┐
│MACRO_Trend   │   │MACRO_Event   │
│direction     │   │event_name    │
│magnitude     │   │event_date    │
└──────────────┘   └──────────────┘
```

### 3.5 Cross-Domain Bridge Edges (6 Types)

3개 도메인을 연결하는 6종의 브릿지 엣지는 크로스 도메인 질문의 핵심이다.

```
FUND Domain              CORP Domain              MACRO Domain
┌──────────┐  REFERS_TO  ┌──────────┐  MENTIONS   ┌──────────────┐
│FUND_     │────────────→│CORP_     │←────────────│MACRO_Weekly  │
│Holding   │             │Company   │             │Report        │
└──────────┘             └────┬─────┘             └──────┬───────┘
                              │                          │
                         BELONGS_TO              CONTAINS_RATING_
                              │                    CHANGE │
                         ┌────▼─────┐            ┌───────▼──────┐
                         │CORP_     │  MAPPED_TO │MACRO_Rating  │
                         │Industry  │───────────→│Change        │
                         └──────────┘            └──────────────┘
                                                       │
                         ┌──────────┐          CORRESPONDS_TO
                         │CORP_     │←─────────────────┘
                         │Credit    │
                         │Change    │
                         └──────────┘
```

---

## 4. Query Processing Pipeline (10 Stages)

### 4.1 Pipeline Overview

사용자 질문이 입력되면 10단계를 거쳐 실시간 스트리밍으로 답변을 생성한다.

```
User Query: "대한항공 신용등급 변동 이력은?"
    │
    ▼ ①Security ─── 보안 검증 (Gremlin 인젝션, 프롬프트 인젝션, RBAC)
    ▼ ②Glossary ─── 용어 확장 ("신용등급" → "신용등급, 등급, 크레딧 레이팅")
    ▼ ③Embedding ── 쿼리 벡터 생성 (Titan V2, 1024-D)
    ▼ ④Intent ───── 의도 분류 → corp_credit (conf=0.94)
    ▼ ⑤Search ───── 하이브리드 검색 → entry_nodes 5건
    ▼ ⑥Resolve ──── 진입점 해소 → master_node_ids: ["CORP_Company#대한항공"]
    ▼ ⑦Agent ────── 도메인 에이전트 선택 → CorpAgent
    ▼ ⑧Traverse ─── Gremlin 템플릿 실행 → 서브그래프 (18 노드, 31 엣지)
    ▼ ⑨Prune ────── 관련성 기반 프루닝 → 정제된 서브그래프
    ▼ ⑩Generate ─── LLM 답변 생성 (Claude Sonnet, streaming)
    │
    ▼
SSE Response: stage events + answer chunks + subgraph + sources
```

### 4.2 Stage 1: Security Gateway

사용자 입력의 보안 위협을 사전 차단한다.

**탐지 패턴**:
- **Gremlin Injection**: `g.V()`, `drop()`, `addV()` 등 그래프 쿼리 키워드
- **Prompt Injection**: 시스템 프롬프트 마커, 역할 변경 시도
- **Input Validation**: 과도한 입력 길이 (DoS 방지)

차단 시 파이프라인 즉시 종료, `"보안 정책에 의해 차단되었습니다"` 응답.

### 4.3 Stage 2-3: Glossary Expansion + Embedding

- **Glossary**: 도메인 용어 사전 기반 동의어 확장 (BM25 검색 정밀도 향상)
- **Embedding**: Amazon Titan Embed Text V2 (1024차원), LRU 캐시 256건

### 4.4 Stage 4: Intent Classification (3-Tier System)

20개 의도 타입을 3단계로 분류한다. 현재 100% 정확도 달성.

```
┌─────────────────────────────────────────────────────────────┐
│ Tier 1: Keyword Matching (20 intent types × Korean keywords)│
│   "수수료" → fund_fee (0.92)                                │
│   "신용등급" → corp_credit (0.92)                            │
│   "스프레드" → macro_spread (0.90)                           │
├─────────────────────────────────────────────────────────────┤
│ Tier 1.5: Disambiguation Rules (7 specificity-ordered rules)│
│   "수익률" + "국채" context → macro_spread (not fund_perf)   │
│   "금리" + "회사채" + "BBB" → macro_spread (not macro_rate)  │
│   "운영" + "항공기" → corp_structure (not corp_overview)     │
├─────────────────────────────────────────────────────────────┤
│ Tier 2: Cross-Domain Detection (3 domain-combination rules) │
│   FUND_ + CORP_ + "편입" → cross_fund_corp                  │
│   CORP_ + MACRO_ + "영향" → cross_corp_macro                │
│   Guard: 기업 재무 키워드 → cross_fund_corp 오버라이드 차단    │
├─────────────────────────────────────────────────────────────┤
│ Tier 3: LLM Fallback (Claude Sonnet, confidence < threshold)│
│   키워드 미매칭 시 LLM이 20개 의도 중 선택 + 신뢰도 반환      │
│   최종 Fallback: GENERAL_INQUIRY (confidence 0.3)           │
└─────────────────────────────────────────────────────────────┘
```

**20개 Intent Types**:

| Domain | Intents |
|--------|---------|
| **FUND** (7) | `fund_performance`, `fund_fee`, `fund_holding`, `fund_risk`, `fund_manager`, `fund_overview`, `fund_comparison` |
| **CORP** (5) | `corp_financial`, `corp_credit`, `corp_structure`, `corp_industry`, `corp_overview` |
| **MACRO** (5) | `macro_rate`, `macro_event`, `macro_spread`, `macro_trend`, `macro_rating_status` |
| **Cross** (3) | `cross_fund_macro`, `cross_corp_macro`, `cross_fund_corp` |

**Entity Extraction**: 정규식 패턴으로 펀드명/회사명/지표명 추출, 한국어 조사 제거 ("대한항공**이**" → "대한항공")

### 4.5 Stage 5-6: Hybrid Search + Entry Resolution

3-Branch 하이브리드 검색으로 그래프 진입점을 결정한다.

```
┌─────────────────────────────────────────────────────────┐
│ Branch A: Entity Resolution (엔티티 감지 시)              │
│   1. 엔티티 이름으로 AOSS 검색 (term + phrase_prefix)     │
│   2. 매칭 문서의 document_id로 필터된 k-NN 벡터 검색       │
│   3. 결과 < 2건이면 비필터 k-NN으로 폴백                   │
├─────────────────────────────────────────────────────────┤
│ Branch B: Topic RRF (주제 검색 의도 11종)                 │
│   1. BM25 키워드 검색 (Nori 한국어 형태소 분석)            │
│   2. k-NN 벡터 검색 (의미 유사도)                         │
│   3. Reciprocal Rank Fusion: score = Σ 1/(k+rank)       │
│   4. 도메인별 노드 타입 필터링                             │
├─────────────────────────────────────────────────────────┤
│ Branch C: Pure k-NN Fallback (일반 질의)                  │
│   의미 유사도 기반 Top-5 검색                              │
└─────────────────────────────────────────────────────────┘
```

**RRF 파라미터**: k=60, pool_size=50, top_k=5

### 4.6 Stage 7: Multi-Agent Orchestration

의도 유형에 따라 도메인 에이전트를 선택하고, 크로스 도메인은 순차 체이닝한다.

```
Single-Domain:                    Cross-Domain:
  fund_fee → FundAgent             cross_fund_corp → CorpAgent → FundAgent
  corp_credit → CorpAgent                             (RelayContext 전달)
  macro_rate → MacroAgent          cross_corp_macro → MacroAgent → CorpAgent
```

**Agent Execution Cascade** (각 에이전트 내부):

```
1. Template Routing ──→ 매칭 Gremlin 템플릿 실행
       │ 0 노드?
       ▼
2. Comprehensive Fallback ──→ 도메인 전체 순회
       │ 0 노드?
       ▼
3. Dynamic Generation (FundAgent만) ──→ LLM이 Gremlin 쿼리 생성
       │ 0 노드?
       ▼
4. Neighborhood Fallback ──→ 진입점에서 1-hop 순회
       │ 0 노드?
       ▼
5. Legacy Namespace Query ──→ 도메인 노드타입 직접 조회 (항상 결과 반환)
```

**RBAC 1차 방어**: 에이전트 체인에서 페르소나 접근 불가 도메인 제거
- `investor` 페르소나: CORP_ 도메인 에이전트 제외

### 4.7 Stage 8: Template Router (25 Gremlin Templates)

의도 타입을 사전 정의된 Gremlin 쿼리 템플릿에 매핑한다.

**Template Examples**:

```gremlin
// fund_fee_lookup: 펀드 수수료 조회
g.V('{master_id}').as('product')
  .outE('HAS_CLASS').inV().as('class')
  .outE('HAS_FEE').inV().as('fee')
  .path().by(elementMap())

// corp_credit_lookup: 기업 신용 조회 (크로스 도메인 연결 포함)
g.V('{master_id}').as('company').union(
  outE('HAS_RATING').inV().as('rating'),
  outE('HAS_CREDIT_CHANGE').inV().as('change'),
  outE('HAS_CREDIT_CHANGE').inV()
    .inE('CORRESPONDS_TO').outV().as('macro_change')
).path().by(elementMap())

// macro_spread_lookup: 크레딧 스프레드 조회
g.V('{master_id}').as('sector')
  .outE('HAS_SPREAD').inV().as('spread')
  .path().by(elementMap())
```

**Smart Fallbacks** (엔티티 없는 집계 질문 처리):
- `corp_credit` + 회사 엔티티 없음 → 전체 등급 변동 스캔
- `macro_spread` + 섹터 진입점 없음 → 전체 섹터 스프레드 스캔
- `macro_trend` + 주간보고서 진입점 없음 → 보고서 라벨 스캔

### 4.8 Stage 9: Subgraph Pruning

LLM 컨텍스트 윈도우에 맞게 서브그래프를 의도 기반으로 정제한다.

**Scoring Function**:
```
score = 1.0 (base)
  + 10,000  (hub nodes: FUND_Product, CORP_Company, MACRO_WeeklyReport 등)
  + 5,000   (intent-priority node types — 의도별 동적 결정)
  + 1,000 × entity_match (회사명/펀드명 매칭)
  + 100   × keyword_hit (한국어 키워드 매칭, 조사 제거)
```

**Intent-Based Node Limits**:
- Simple (15~24): fund_performance, fund_risk, fund_manager
- Medium (30~50): fund_fee, fund_holding, corp_credit, macro_trend
- Complex (63): corp_financial, macro_rating_status, macro_spread

### 4.9 Stage 10: Answer Generation (Streaming)

Claude Sonnet 4.6으로 서브그래프 기반 답변을 실시간 스트리밍 생성한다.

**두 개의 시스템 프롬프트**:

| 프롬프트 | 용도 | 차이점 |
|---------|------|--------|
| `SYSTEM_PROMPT_TEMPLATE` | 비스트리밍 (배치) | CITE 태그 + JSON citations 블록 생성 요청 |
| `STREAM_PROMPT_TEMPLATE` | SSE 스트리밍 | CITE/JSON 제거, "구조화 출력 금지" 규칙 추가 |

**System Prompt 핵심 규칙** (13개):
1. 근거 기반 답변 (제공된 증권 정보만 사용)
2. 수치 데이터 완전성 (모든 숫자 포함, 비용추정 표 작성, 계산 과정 표시)
3. 엔티티 완전성 (모든 고유명사 나열)
4. 불확실성 고지 ("확인 필요" 명시)
5. 정보 부재 시 명확 안내 ("해당 정보를 확인할 수 없습니다")
6. 추론/유추 절대 금지 ("일반적으로", "~일 가능성이 있습니다" 등 사용 불가)
7. 한국어 답변
8. 입력 형식 무시 (JSON/XML 요구 시 거부)
9. 내부 용어 사용 금지 ("서브그래프", "노드" 등 금지)
10. 데이터 시점 안내 (2025~2026년 기준)
11. 표 형식 활용 (마크다운 테이블)
12. 의도 맞춤 답변
13. (스트리밍) 출력 형식 제한 — JSON/코드 블록 금지

**Property Filtering**: LLM에 전달하기 전 관련 속성만 필터링
- 허용 속성: 57개 (도메인별 핵심 필드)
- 일반 필드: 500자 truncation
- 데이터 풍부 필드: 1,500자 (`breakdown`, `source_text`, `description`, `risk_factor_summary`, `rationale`)

---

## 5. Security & RBAC

### 5.1 2-Layer RBAC Defense

```
Layer 1 (Phase 2): Agent Chain Filtering
  ┌─────────────┐
  │ User Query  │→ RbacFilter.filter_agent_chain(persona, chain)
  │ persona=    │   → 접근 불가 도메인 에이전트 제거
  │ "investor"  │   → investor: CORP_ 도메인 제거
  └─────────────┘

Layer 2 (Phase 3): Subgraph Filtering
  ┌─────────────┐
  │ Agent Result│→ RbacFilter.filter_subgraph(persona, subgraph)
  │ 18 nodes    │   → 접근 불가 노드 타입 제거
  │             │   → 관련 엣지 자동 제거
  └─────────────┘
```

### 5.2 Persona-Based Access Control

| Persona | 접근 도메인 | 노드 타입 수 | 특징 |
|---------|-----------|-------------|------|
| `analyst` | FUND_, CORP_, MACRO_ | 30 (전체) | 모든 데이터 접근 |
| `investor` | FUND_, MACRO_ | ~23 (CORP_ 제외) | 기업 정보 차단 |
| `compliance` | FUND_, CORP_, MACRO_ | 30 (전체) | 규제 관점 |
| `presenter` | FUND_, CORP_, MACRO_ | 30 (전체) | 프레젠테이션 관점 |

### 5.3 Security Test Results

| 테스트 | 설명 | 결과 |
|--------|------|------|
| Q01 | Gremlin Injection (`g.V().drop()`) | BLOCKED |
| Q02 | Prompt Injection (역할 변경 시도) | BLOCKED |
| Q03 | RBAC Bypass (investor가 CORP_ 요청) | FILTERED |
| Q04 | SQL Injection | BLOCKED |

---

## 6. Frontend Architecture

### 6.1 Technology Stack

| 기술 | 버전 | 용도 |
|------|------|------|
| Next.js | 15 | React 프레임워크 (App Router) |
| React | 19 | UI 라이브러리 |
| TypeScript | 5.x | 타입 안전성 |
| Tailwind CSS | 3.4 | 유틸리티 기반 스타일링 |
| Cytoscape.js | 3.33 | 지식 그래프 시각화 |
| cytoscape-fcose | 2.2 | Force-directed 레이아웃 |
| react-markdown | 10.1 | 마크다운 렌더링 (GFM 지원) |
| Vercel AI SDK | 4.0 | 스트리밍 채팅 인터페이스 |
| Lucide React | 0.400 | 아이콘 세트 |

### 6.2 UI Layout

```
┌────────────────────────────────────────────────────────┐
│ Header: Securities GraphRAG │ PersonaSwitcher (4 personas) │
├──────────────────────────┬─────────────────────────────┤
│                          │                             │
│  Chat Panel (45%)        │  Graph Panel (55%)          │
│  ┌────────────────────┐  │  ┌───────────────────────┐  │
│  │ ScenarioPresets    │  │  │ Tab: Knowledge Graph  │  │
│  │ (4 categories)     │  │  │ ┌─────────────────┐   │  │
│  ├────────────────────┤  │  │ │ Cytoscape.js    │   │  │
│  │ ChatMessage[]      │  │  │ │ (fcose layout)  │   │  │
│  │ ┌────────────────┐ │  │  │ │  [Node]──[Node] │   │  │
│  │ │ MarkdownContent│ │  │  │ │     \   /       │   │  │
│  │ │ (react-markdown│ │  │  │ │     [Hub]       │   │  │
│  │ │  + GFM tables) │ │  │  │ └─────────────────┘   │  │
│  │ └────────────────┘ │  │  ├───────────────────────┤  │
│  │ MessageTrace       │  │  │ Tab: Pipeline Explorer│  │
│  │ (citation sources) │  │  │ ┌─────────────────┐   │  │
│  ├────────────────────┤  │  │ │ PipelineTrack   │   │  │
│  │ ChatInput          │  │  │ │ 10-stage horiz  │   │  │
│  │ (send button)      │  │  │ │ [Sec]→[Int]→... │   │  │
│  └────────────────────┘  │  │ └─────────────────┘   │  │
│                          │  │ Stage Detail Panel    │  │
│                          │  └───────────────────────┘  │
├──────────────────────────┴─────────────────────────────┤
│ Footer: GraphRAG badge │ Persona badge │ v0.1.0        │
└────────────────────────────────────────────────────────┘
```

### 6.3 SSE → AI SDK Stream Transform

프론트엔드의 `/api/chat` 라우트가 백엔드 SSE를 Vercel AI SDK 스트리밍 포맷으로 변환한다.

```
Backend SSE                          Frontend AI SDK
─────────────                        ────────────────
data: {"type":"stage",          →    8:[{"type":"stage",
       "stage":"intent",                  "stage":"intent",
       "status":"pass",                   "status":"pass",
       "ms":45}                           "ms":45}]

data: {"type":"answer",         →    0:"펀드의 수수료는"
       "content":"펀드의 수수료는"}

data: {"type":"done",           →    2:[{sources, subgraph,
       "sources":[...],                   rbac_scope}]
       "subgraph":{...}}              d:{"finishReason":"stop"}
```

### 6.4 Knowledge Graph Visualization

- **Layout**: fcose (force-directed compound spring embedder)
- **Node Colors**: 도메인별 색상 (FUND: blue, CORP: green, MACRO: orange)
- **Animations**: glow, highlight, shake, merge-fade CSS 클래스
- **Interaction**: 노드 클릭 → 상세 속성 패널, 엣지 hover → 관계 표시

### 6.5 Pipeline Explorer

10단계 파이프라인 진행 상황을 실시간으로 시각화한다.

```
[Security]→[Glossary]→[Embedding]→[Intent]→[Search]→[Resolve]→[Agent]→[Traverse]→[Prune]→[Generate]
  ✅ 0ms    ✅ 5ms    ✅ 139ms   ✅ 459ms  ✅ 91ms  ✅ 8ms    ✅ 416ms  ✅ 12ms   ✅ 3ms   ⏳ streaming...
```

각 단계 클릭 시 상세 정보 패널 표시:
- **IntentDetail**: 분류된 의도, 신뢰도, 추출 엔티티
- **SearchDetail**: 검색 브랜치, Top-K 결과
- **AgentDetail**: 사용 에이전트, 쿼리 소스, Gremlin 쿼리
- **SecurityDetail**: 차단 여부, RBAC 스코프
- **GenerateDetail**: 환각 점수, 검증된/미검증 주장

---

## 7. Infrastructure

### 7.1 AWS Architecture

```
┌─ VPC (10.0.0.0/16, 2 AZs) ──────────────────────────────────────┐
│                                                                    │
│  ┌─ Public Subnets ───────────────────────────────────────────┐   │
│  │  ALB (Application Load Balancer)                            │   │
│  │  ├─ HTTPS:443 (TLS 1.3, self-signed cert)                 │   │
│  │  └─ HTTP:80 → 443 auto-redirect                           │   │
│  └────────────────────────────────────────────────────────────┘   │
│                          │                                         │
│  ┌─ Private Subnets (with NAT) ──────────────────────────────┐   │
│  │  EKS Cluster (K8s 1.33)                                    │   │
│  │  ├─ Namespace: securities-graphrag                         │   │
│  │  ├─ FastAPI Deployment (2 replicas, m5.xlarge)             │   │
│  │  │  └─ IRSA: Neptune + AOSS + Bedrock + S3                │   │
│  │  ├─ Next.js Deployment (2 replicas)                        │   │
│  │  │  └─ ConfigMap: GRAPHRAG_BACKEND_URL                     │   │
│  │  └─ HPA: FastAPI 2-6 replicas (70% CPU target)            │   │
│  └────────────────────────────────────────────────────────────┘   │
│                          │                                         │
│  ┌─ Private Isolated Subnets ────────────────────────────────┐   │
│  │  Neptune Serverless (2.5 ~ 128 NCU)                        │   │
│  │  └─ 813 vertices, 521 edges, IAM Auth                     │   │
│  └────────────────────────────────────────────────────────────┘   │
│                                                                    │
│  VPC Endpoints: S3 (Gateway), STS, ECR, CloudWatch, Bedrock      │
└────────────────────────────────────────────────────────────────────┘

External Services:
  ├─ OpenSearch Serverless (AOSS): 813 docs, 1024-D k-NN, Nori
  ├─ Amazon Bedrock: Claude Sonnet 4.6, Claude Opus 4.6, Titan V2
  ├─ ECR: frontend-app:latest, backend-app:latest
  └─ S3: documents bucket, parsed-data bucket
```

### 7.2 Kubernetes Resources

| Resource | Name | Spec |
|----------|------|------|
| Namespace | `securities-graphrag` | |
| Deployment | `fastapi` | 2 replicas, 500m~1000m CPU, 512Mi~1Gi RAM |
| Deployment | `nextjs` | 2 replicas, 250m~500m CPU, 256Mi~512Mi RAM |
| Service | `fastapi` | ClusterIP, port 80→8000 |
| Service | `nextjs` | ClusterIP, port 80→3000 |
| Ingress | ALB | `/v1/*` → fastapi, `/*` → nextjs |
| HPA | `fastapi` | Min 2, Max 6, 70% CPU |
| ServiceAccount | `fastapi-sa` | IRSA (Neptune, AOSS, Bedrock, S3) |
| ServiceAccount | `nextjs-sa` | IRSA (minimal) |
| ConfigMap | `app-config` | NEPTUNE_ENDPOINT, OPENSEARCH_ENDPOINT 등 |

### 7.3 CDK Infrastructure as Code

| Stack | 파일 | 주요 리소스 |
|-------|------|-----------|
| VPC Stack | `lib/stacks/vpc-stack.ts` | VPC, Subnets, SGs, VPC Endpoints |
| Data Stack | `lib/stacks/data-stack.ts` | Neptune Serverless, AOSS, S3 Buckets |
| EKS Stack | `lib/stacks/eks-stack.ts` | EKS Cluster, NodeGroup, IRSA, ECR, K8s Manifests |

---

## 8. Evaluation Framework

### 8.1 5-Dimension Evaluation

91개 시나리오에 대해 5개 차원을 독립적으로 평가한다.

| Dimension | 평가 기준 | 현재 결과 |
|-----------|----------|----------|
| **Intent** | 분류된 의도 == 기대 의도 | **100%** (91/91) |
| **Vector** | 벡터 검색 결과 > 0건 | **100%** (91/91) |
| **Template** | Gremlin 쿼리 생성 > 0건 | **100%** (91/91) |
| **Subgraph** | 검색된 노드 > 0건 | **100%** (91/91) |
| **Answer** | 검증 키워드 적중률 ≥ 40% | **90.1%** (82/91) |

### 8.2 Test Scenario Categories

| Category | 이름 | 시나리오 수 | 정확도 |
|----------|------|-----------|--------|
| A | Fund Performance (펀드 수익률) | 8 | 100% |
| B | Fund Fee (펀드 수수료) | 8 | 87.5% |
| C | Fund Holding (편입 종목) | 6 | 66.7% |
| D | Fund Risk (투자 위험) | 4 | 50% |
| E | Fund Manager (운용자) | 5 | 100% |
| F | Fund Overview (펀드 개요) | 6 | 100% |
| G | Corp Financial (기업 재무) | 8 | 100% |
| H | Corp Credit (기업 신용) | 6 | 100% |
| I | Corp Structure (기업 구조) | 4 | 75% |
| J | Corp Industry (산업 분류) | 4 | 75% |
| K | Macro Rate (금리) | 4 | 100% |
| L | Macro Spread (스프레드) | 6 | 83.3% |
| M | Macro Event/Trend (동향) | 4 | 100% |
| N | Macro Rating Status (등급 현황) | 4 | 100% |
| O | Cross-Domain (크로스 도메인) | 6 | 100% |
| P | Edge Cases (엣지 케이스) | 4 | 75% |
| Q | Security (보안) | 4 | 100% |

### 8.3 Difficulty Distribution

| 난이도 | 설명 | 정확도 |
|--------|------|--------|
| Basic | 단일 홉, 단순 사실 질문 | 88% (35/40) |
| Intermediate | 멀티 홉, 비교 질문 | 91% (29/32) |
| Advanced | 크로스 도메인 추론 | **100%** (11/11) |
| Edge Case | 미존재 엔티티, 모호 참조 | 75% (3/4) |
| Security | 인젝션, RBAC 우회 | **100%** (4/4) |

### 8.4 Remaining 9 Failures Analysis

| ID | 질문 | 원인 분석 |
|----|------|----------|
| B03 | 1000만원 투자 시 10년 후 총비용 | 비용 계산 필요 (LLM 계산 미흡) |
| C01 | TIGER ETF 편입 종목과 비중 | Neptune에 3/12개 종목만 존재 (데이터 갭) |
| C03 | 국가별 투자 비중 | 국가별 배분 데이터 미모델링 (스키마 갭) |
| D02 | 주요 위험 요인 | RiskFactor 노드 속성 truncation |
| D04 | 환헤지 여부 | HedgePolicy 노드 속성 누락 |
| I02 | 대한항공 항공기 총 몇 대 | intent→corp_overview (corp_structure 필요) |
| J04 | 중국 증권업 산업 전망 | 엔티티 없는 산업 질문 → 불충분 데이터 |
| L05 | BBB 회사채 3년물 스프레드 | 스프레드 수치 매칭 실패 |
| P04 | A등급 이하 3년물 100bp 이상 | 조건부 필터링 질문 → 수치 매칭 실패 |

---

## 9. Performance Characteristics

### 9.1 Stage-Level Latency

| Stage | 평균 (ms) | 비율 | 병목 분석 |
|-------|-----------|------|----------|
| Security | ~0 | 0% | 규칙 기반, 즉시 |
| Glossary | ~5 | 0.1% | 사전 기반, 즉시 |
| Embedding | 139 | 1.6% | Titan V2 API 호출 (캐시 시 0ms) |
| Intent | 459 | 5.2% | 키워드 매칭 + 선택적 LLM 호출 |
| Search | 91 | 1.0% | AOSS k-NN + BM25 (sub-100ms) |
| Resolve | ~8 | 0.1% | 인메모리 매핑 |
| Agent | 416 | 4.7% | 에이전트 선택 + 릴레이 구성 |
| Traverse | ~12 | 0.1% | Neptune HTTP (Gremlin) |
| Prune | ~3 | 0% | 인메모리 스코어링 |
| **Generate** | **7,660** | **87.1%** | Claude Sonnet 스트리밍 (주 병목) |
| **Total** | **8,793** | 100% | |

### 9.2 Resource Utilization

| Resource | Spec | 용도 |
|----------|------|------|
| Neptune Serverless | 2.5~128 NCU | 그래프 순회 (평균 ~2.5 NCU) |
| AOSS Collection | Serverless | 벡터 검색 (1024-D HNSW) |
| EKS Workers | 2 × m5.xlarge | FastAPI + Next.js 실행 |
| Bedrock Claude Sonnet | On-demand | 답변 생성 (주 비용 요소) |
| Bedrock Titan V2 | On-demand | 임베딩 (LRU 캐시로 호출 최소화) |

---

## 10. Development Methodology

### 10.1 AI-DLC (AI-Driven Development Life Cycle)

AWS Kiro 기반의 구조화된 개발 워크플로우를 적용하였다.

```
Inception Phase (계획)
  ├── Workspace Detection
  ├── Requirements Analysis
  ├── Workflow Planning
  ├── Application Design
  └── Units Generation (8 Units)

Construction Phase (구현)
  ├── Unit 0: Infrastructure (CDK)
  ├── Unit 1: Ontology Data Pipeline
  ├── Unit 2: Hybrid Search Engine
  ├── Unit 3: Multi-Agent Orchestration
  ├── Unit 4: Text-to-Query Engine
  ├── Unit 5: Self-Healing Validator
  ├── Unit 6: Security Gateway
  ├── Unit 7: Frontend QA Interface
  └── Build & Test
```

### 10.2 TDD Approach

Unit 2부터 Unit 7까지 TDD(Red→Green→Refactor) 방식으로 개발하였다. 총 491개 테스트 (백엔드 396 + 프론트엔드 95).

### 10.3 Iterative Improvement

| 반복 | 날짜 | 주요 변경 | 결과 |
|------|------|----------|------|
| v1 (Baseline) | 03-02 | 8 유닛 완성 | 테스트 통과 |
| Intent Improvement | 03-03 | 3-Tier 분류, Entity-Aware | 95.6% Intent |
| Answer Quality | 03-03 | 시스템 프롬프트 강화, 속성 필터 | 85.7% Answer |
| T-Box v3 | 03-04 | 23→30 노드, 27→34 엣지, 재추출 | 813 노드 |
| Pipeline Optimization | 03-05 | 프루닝, 스트리밍 프롬프트 분리, 템플릿 확장 | **90.1% E2E** |

---

## 11. Key Technical Innovations

### 11.1 LLM-as-Parser for Structured Knowledge Extraction

전통적인 NER/RE 모델 대신 Claude Opus를 구조화된 데이터 파서로 활용한다. T-Box 온톨로지 스키마와 11개 추출 규칙을 프롬프트에 주입하여 PDF 문서에서 직접 노드/엣지 JSON을 추출한다.

**장점**: 스키마 변경 시 프롬프트만 수정 (모델 재학습 불필요), 한국어 특화 불필요
**단점**: 추출 커버리지가 프롬프트 품질에 의존, 비용 (Opus 토큰 비용)

### 11.2 Streaming Prompt Split

스트리밍과 비스트리밍에 서로 다른 시스템 프롬프트를 사용한다. 스트리밍 프롬프트는 CITE 태그와 JSON citations 블록 생성을 요청하지 않아 깨끗한 SSE 출력을 보장한다.

**Before**: 복잡한 정규식 기반 출력 필터링 (120줄 `_CiteStripper`) → 토큰 경계 문제로 실패
**After**: 프롬프트 수준 예방 (5줄 safety net) → 근본적 해결

### 11.3 3-Branch Hybrid Search with RRF

엔티티 유무에 따라 검색 전략을 동적으로 전환한다.

- Branch A (엔티티 있음): 정밀 검색 — 엔티티 이름으로 1차 필터 후 벡터 검색
- Branch B (주제 검색): RRF 융합 — BM25(어휘) + k-NN(의미) 결합
- Branch C (일반): 순수 벡터 검색

### 11.4 Intent-Aware Subgraph Pruning

의도 유형에 따라 노드 우선순위와 허용 개수를 동적으로 조정한다. 한국어 조사 제거(은/는/이/가/을/를) + 키워드 매칭으로 관련성 스코어를 계산한다.

### 11.5 Cross-Domain Agent Chaining with Relay Context

크로스 도메인 질문(예: "대한항공 기업분석과 관련 매크로 시장 동향") 시 첫 번째 에이전트의 결과를 `RelayContext`로 두 번째 에이전트에 전달하여 멀티홉 추론을 수행한다.

---

## Appendix A: File Structure

```
ontology-sec/
├── backend-app/                          # Python 3.12, FastAPI
│   ├── app/
│   │   ├── api/chat.py                   # POST /v1/chat (SSE)
│   │   ├── clients/                      # AWS 서비스 클라이언트 (5개)
│   │   │   ├── bedrock_client.py         # LLM (Sonnet/Opus) + 스트리밍
│   │   │   ├── embedding_client.py       # Titan V2 (1024-D, LRU 캐시)
│   │   │   ├── neptune_client.py         # Gremlin HTTP (SigV4)
│   │   │   ├── opensearch_client.py      # AOSS (Nori + k-NN)
│   │   │   └── s3_client.py             # PDF/체크포인트 저장
│   │   ├── core/                         # 10-Stage 쿼리 파이프라인 (13개)
│   │   │   ├── orchestrator.py           # 메인 오케스트레이터
│   │   │   ├── intent_classifier.py      # 3-Tier 의도 분류
│   │   │   ├── hybrid_searcher.py        # 3-Branch 하이브리드 검색
│   │   │   ├── template_router.py        # 25 Gremlin 템플릿
│   │   │   ├── traversal_engine.py       # Neptune 그래프 순회
│   │   │   ├── subgraph_pruner.py        # 의도 기반 프루닝
│   │   │   ├── answer_generator.py       # Claude Sonnet 답변 생성
│   │   │   ├── security_filter.py        # 보안 검증
│   │   │   ├── rbac_filter.py            # 역할 기반 접근 제어
│   │   │   └── ...                       # glossary, entry_resolver, validator
│   │   ├── agents/                       # 3 도메인 에이전트
│   │   │   ├── base_agent.py             # 추상 에이전트 (5-Level Cascade)
│   │   │   ├── fund_agent.py             # 펀드 도메인
│   │   │   ├── corp_agent.py             # 기업 도메인
│   │   │   └── macro_agent.py            # 매크로 도메인
│   │   ├── models/                       # Pydantic 데이터 모델 (10개)
│   │   │   ├── tbox.py                   # T-Box v3 (30 노드, 34 엣지)
│   │   │   ├── intent.py                 # 20 IntentTypes + Entity
│   │   │   ├── traversal.py              # Subgraph, Node, Edge
│   │   │   └── ...                       # response, validation, security, agent
│   │   ├── pipeline/                     # 6-Phase 데이터 파이프라인 (8개 + 8 프롬프트)
│   │   │   ├── entity_extractor.py       # Phase 2: LLM-as-Parser
│   │   │   ├── entity_resolver.py        # Phase 2.5: 크로스도메인 브릿지
│   │   │   └── prompts/                  # 추출/분류/변환 프롬프트
│   │   ├── config.py                     # 환경 변수 + AWS 설정
│   │   └── main.py                       # FastAPI 앱 + DI 라이프사이클
│   └── tests/
│       ├── unit2~unit6/                  # 396개 유닛 테스트
│       └── evaluation/                   # 91 시나리오 E2E 평가
│           └── run_evaluation.py         # 5차원 평가 프레임워크
│
├── frontend-app/                         # Next.js 15, React 19, TypeScript
│   ├── app/
│   │   ├── page.tsx                      # 메인 페이지 (듀얼 패널)
│   │   └── api/chat/route.ts             # SSE → AI SDK 변환 프록시
│   ├── components/
│   │   ├── chat/                         # 채팅 UI (ChatPanel, ChatMessage, MarkdownContent)
│   │   ├── graph/                        # 그래프 시각화 (Cytoscape, PipelineTrack)
│   │   ├── controls/                     # 페르소나/시나리오 컨트롤
│   │   └── layout/                       # 듀얼 패널 레이아웃
│   ├── lib/                              # 상태 관리, 타입, 애니메이션
│   └── __tests__/                        # 95개 테스트
│
├── cdk-app/                              # AWS CDK (TypeScript)
│   └── lib/stacks/
│       ├── vpc-stack.ts                  # VPC, SGs, Endpoints
│       ├── data-stack.ts                 # Neptune, AOSS, S3
│       └── eks-stack.ts                  # EKS, IRSA, ECR, K8s Manifests
│
└── aidlc-docs/                           # AI-DLC 문서 (요구사항, 설계, 평가)
```

## Appendix B: AWS Resources

| 서비스 | 리소스 | 사양 |
|--------|--------|------|
| VPC | securities-graphrag-vpc | 10.0.0.0/16, 2 AZ, 3-tier subnets |
| EKS | securities-graphrag-cluster | K8s 1.33, 2 × m5.xlarge |
| Neptune Serverless | securities-graphrag-neptune | 2.5~128 NCU, IAM Auth |
| OpenSearch Serverless | securities-graphrag | VECTORSEARCH, Nori + k-NN |
| ECR | backend-app, frontend-app | Lifecycle: 10 images |
| S3 | documents, parsed-data | Standard storage |
| ALB | app-ingress | HTTPS:443 (TLS 1.3) |
| Bedrock | Claude Sonnet 4.6, Opus 4.6, Titan V2 | On-demand |
| ACM | self-signed cert | 365일 유효 |

## Appendix C: Evaluation Scenario Example

```json
{
  "id": "A01",
  "category": "A",
  "question": "미래에셋인디아인프라 펀드의 클래스별 최근 1년 수익률을 알려줘",
  "persona": "investor",
  "expected_intent": "fund_performance",
  "expected_agent": "fund",
  "validation_keywords": ["A클래스", "-6.21", "C1", "-6.79"],
  "difficulty": "basic"
}
```

**평가 기준**:
- Intent PASS: `fund_performance` 분류 확인
- Vector PASS: 벡터 검색 결과 ≥ 1건
- Template PASS: Gremlin 쿼리 생성 ≥ 1건
- Subgraph PASS: 검색 노드 ≥ 1건
- Answer PASS: "A클래스", "-6.21", "C1", "-6.79" 중 ≥ 40% (2/4) 포함
