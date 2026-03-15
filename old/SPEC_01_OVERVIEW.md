# QA Pipeline 요구사항 SPEC - 01. 시스템 개요

## 1. 시스템 목적

증권사의 상품 정보(펀드 투자설명서, 기업 신용평가 보고서, 매크로 리서치 등)를 온톨로지 그래프로 구조화한 Knowledge Graph가 있다. 이 Graph를 기반으로 사용자의 자연어 질의에 대해 정확한 답변을 생성하는 QA(Question Answering) 시스템을 구축한다.

Data Pipeline(문서 수집 -> 그래프 적재)은 별도 팀이 구현하며, 이 SPEC은 **QA Pipeline(질의 -> 답변 생성)** 과 이를 위한 **Frontend/Backend**를 다룬다.

---

## 2. 시스템 아키텍처

### 2.1 전체 구성

시스템은 크게 3개 레이어로 구성된다.

- **Frontend**: 사용자가 질문을 입력하고, 답변과 그래프 시각화를 확인하는 웹 UI
- **Backend**: 질의를 받아 다단계 QA Pipeline을 실행하고, 스트리밍으로 답변을 반환하는 API 서버
- **Data Store**: Knowledge Graph(Graph DB), 벡터 검색(Vector DB), LLM 호출 등 외부 서비스

### 2.2 통신 방식

- Frontend -> Backend: REST API 호출, 답변은 SSE(Server-Sent Events) 스트리밍으로 수신
- Backend -> Data Store: 각 저장소별 SDK/API 호출 (Gremlin, OpenSearch, Bedrock 등)

### 2.3 기술 스택

| 레이어 | 기술 | 비고 |
|--------|------|------|
| Frontend | Next.js (App Router), React, TypeScript | Vercel AI SDK로 SSE 처리 |
| Frontend 시각화 | Cytoscape.js | 그래프 시각화 + 애니메이션 |
| Backend | FastAPI, Python 3.12+ | Pydantic v2로 데이터 모델링 |
| Graph DB | Amazon Neptune (Gremlin) | 온톨로지 그래프 저장/탐색 |
| Vector DB | Amazon OpenSearch Serverless | 한국어 형태소 분석(Nori) + kNN 벡터 검색 |
| LLM | Amazon Bedrock (Claude, Titan Embed) | 의도 분류, 답변 생성, 임베딩 |
| Infra | AWS CDK, EKS, ALB | 컨테이너 기반 배포 |

---

## 3. 도메인 모델 (Knowledge Graph 온톨로지)

### 3.1 도메인 구분

Knowledge Graph는 3개 도메인으로 구분된다.

| 도메인 | 설명 | 예시 데이터 |
|--------|------|------------|
| FUND (펀드) | 펀드 상품, 수수료, 수익률, 보유종목, 리스크 등 | 인디아인프라펀드, TIGER 차이나증권 ETF 등 |
| CORP (기업) | 기업 신용평가, 재무지표, 산업분류 등 | 대한항공, 삼성전자 등 38개 기업 |
| MACRO (매크로) | 거시경제 지표, 금리, 신용스프레드, 주간 리포트 등 | 기준금리, 신용스프레드, 투자자 수급 등 |

### 3.2 노드 타입

각 도메인별 노드 타입은 다음과 같다. (총 30개)

- **FUND** (14개): Product(상품), Class(클래스), Fee(수수료), Risk(리스크등급), Benchmark(벤치마크), Strategy(운용전략), Holding(보유종목), Performance(수익률), Manager(운용사), Classification(분류), CostProjection(비용추정), RiskFactor(위험요인), HedgePolicy(헤지정책), ProductFamily(상품군)
- **CORP** (7개): Company(기업), Industry(산업), CreditRating(신용등급), CreditChange(등급변동), FinancialMetric(재무지표), Subsidiary(자회사), OperationalMetric(운영지표)
- **MACRO** (9개): WeeklyReport(주간리포트), Indicator(지표), Trend(추세), Event(이벤트), CreditSpread(신용스프레드), Sector(섹터), RatingChange(등급변동), InvestorFlow(투자자수급), Strategy(투자전략)

### 3.3 엣지 타입

노드 간 관계를 나타내는 엣지 타입은 총 34개이다.

- **도메인 내 엣지**: 각 도메인 내부의 노드를 연결 (예: Product --HAS_FEE--> Fee)
- **크로스 도메인 엣지 (Bridge Edge)**: 서로 다른 도메인의 노드를 연결 (예: REFERS_TO, MENTIONS, MAPPED_TO, CORRESPONDS_TO, IMPACTS 등 6개)

### 3.4 마스터 노드

각 도메인에는 중심 역할을 하는 마스터 노드가 있다.
- FUND: Product (펀드 상품)
- CORP: Company (기업)
- MACRO: Indicator (거시경제 지표)

마스터 노드는 그래프 탐색의 시작점이 되며, 시각화에서도 더 크게 표시된다.

---

## 4. 사용자 역할 (페르소나)

시스템은 4가지 사용자 역할을 지원하며, 역할에 따라 접근 가능한 데이터 범위가 달라진다.

| 페르소나 | 접근 가능 도메인 | 비고 |
|----------|----------------|------|
| Analyst (애널리스트) | FUND, CORP, MACRO 전체 | 모든 데이터 접근, 파이프라인 추적 가능 |
| Investor (투자자) | FUND, MACRO만 | CORP 도메인 접근 불가 |
| Compliance (준법감시) | FUND, CORP, MACRO 전체 | 모든 데이터 접근 가능 |
| Presenter (발표자) | FUND, CORP, MACRO 전체 | 데이터는 접근 가능하나, 출처(Source) 및 파이프라인 추적(Trace) 표시 안됨 |

---

## 5. 질의 의도 (Intent) 분류 체계

사용자 질의는 20가지 의도 중 하나로 분류된다.

### 5.1 단일 도메인 의도

**FUND 관련 (7개)**:
- 펀드 개요, 수익률, 수수료, 보유종목, 리스크, 운용사, 펀드 비교

**CORP 관련 (5개)**:
- 기업 개요, 신용등급, 재무분석, 기업구조, 산업분류

**MACRO 관련 (5개)**:
- 금리, 신용스프레드, 추세, 이벤트, 등급현황

### 5.2 크로스 도메인 의도 (3개)
- FUND + MACRO 연계 (예: "금리 변동이 펀드 수익률에 미치는 영향")
- CORP + MACRO 연계 (예: "거시경제가 기업 신용등급에 미치는 영향")
- FUND + CORP 연계 (예: "펀드가 보유한 기업의 신용등급")

---

## 6. 평가 시나리오 개요

시스템의 정확도를 검증하기 위해 82개의 평가 시나리오가 정의되어 있다.

- 17개 카테고리 (펀드 수익률, 수수료, 보유종목, 리스크, 기업 신용, 매크로 추세 등)
- 난이도 3단계: Basic, Intermediate, Advanced
- 각 시나리오에는 기대 의도, 기대 검색 결과, 기대 답변 내용이 명시되어 있다
- 목표 정확도: 전체 90% 이상
