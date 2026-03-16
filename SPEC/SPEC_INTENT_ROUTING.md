# Intent Routing 고도화 요구사항 SPEC

## 1. 배경 및 목적

### 1.1 현재 상태 (AS-IS)

현재 QA Pipeline의 의도 분류(Stage 3)는 2단계 전략을 사용한다:

1. **키워드 매칭 (1단계)**: 한국어 키워드 기반으로 10개 ETF 의도를 분류 (confidence >= 0.5이면 사용)
2. **LLM 폴백 (2단계)**: 키워드 매칭 실패 시 Bedrock LLM 호출

이 방식의 한계:
- **표현 변형에 약함**: "수수료", "총보수", "fee", "expense ratio" 등 같은 의도의 다양한 표현을 규칙으로 커버하기 어려움
- **혼합형 질문 처리 불가**: "총보수와 설명서상 위험요인을 같이 알려줘" 같은 복합 질의를 단일 경로로만 분류
- **LLM 폴백의 비효율**: 규칙 실패 시에만 LLM을 호출하므로, 가벼운 semantic 분류로 해결 가능한 질의에도 비싼 LLM을 사용
- **의도 체계가 ETF에 한정**: `etf_fee`, `etf_strategy` 등 ETF 도메인만 지원, 펀드/채권 확장 시 의도 유형이 폭발적으로 증가

### 1.2 목표 상태 (TO-BE)

의도 분류와 쿼리 라우팅을 다음과 같이 고도화한다:

1. **Semantic Router**: 키워드 매칭을 임베딩 기반 의미 분류로 대체
2. **계층형 분류**: "질문 성격(Intent Family)" -> "실행 전략(Route)" 2단계 분류
3. **Structured LLM Judge**: 자연어 폴백 대신 JSON 형태의 구조화된 라우팅 결정
4. **Confidence 기반 실행**: 확신도에 따라 단일 경로 / 복수 경로 fan-out / 안전 폴백 선택
5. **선택적 검색(Selective Retrieval)**: 모든 소스를 항상 조회하지 않고, 필요한 소스만 선택적으로 조회

### 1.3 설계 원칙

- **기존 파이프라인 구조 유지**: 10-Stage 파이프라인 아키텍처는 변경하지 않음. Stage 3(Intent + Routing)의 내부 로직만 교체
- **점진적 적용**: Phase별로 나눠 검증하며 적용
- **하위 호환**: 기존 `RetrievalPlan` enum과 `Intent` 모델은 확장하되 기존 값 유지
- **키워드 규칙은 약한 힌트로 보존**: 완전히 제거하지 않고, semantic router의 보조 신호로 활용

---

## 2. Intent Taxonomy (의도 분류 체계)

### 2.1 계층형 분류 구조

기존의 평면적 의도 유형(`etf_fee`, `etf_strategy` 등)을 **2계층 구조**로 재설계한다.

#### 1계층: Intent Family (질문 성격)

질문의 본질적 성격을 분류한다. 도메인(ETF/펀드/채권)에 독립적이다.

| Intent Family | 설명 | 대표 질문 예시 |
|---------------|------|---------------|
| `structured_fact` | 정확한 값, 필터, 정렬, 집계, 비교 | "총보수 얼마야?", "수익률 상위 5개" |
| `semantic_lookup` | 문서 문장 검색, 의미 기반 탐색, 요약 | "환헤지 설명 찾아줘", "투자 포인트 요약" |
| `relational_reasoning` | 엔티티 관계, 연결 경로, multi-hop | "이 ETF와 연관된 지수/운용사 설명" |
| `mixed_fact_plus_context` | 정확한 값 + 문서 근거 | "총보수와 설명서상 리스크 같이 알려줘" |
| `mixed_relation_plus_context` | 관계 탐색 + 문서 근거 | "유사 ETF를 관계 기반으로 찾고 설명도" |
| `mixed_full` | 값 + 관계 + 문서 모두 필요 | "속성, 연결 구조, 설명서 근거까지 종합" |
| `ambiguous` | 대상/기간/엔티티가 모호 | "이 상품 괜찮아?", "좋은 ETF 있어?" |

#### 2계층: Route (실행 전략)

Intent Family에 기반하여 구체적인 검색 실행 전략을 결정한다.

| Route | 조회할 소스 | 실행 방식 |
|-------|-----------|----------|
| `sql_only` | RDB만 | 단일 소스 조회 |
| `vector_only` | Vector DB만 | 의미적 유사도 검색 |
| `graph_only` | Graph DB만 | 관계/구조 탐색 |
| `sql_then_vector` | RDB 먼저, 이후 Vector 보충 | 순차 실행 |
| `graph_then_vector` | Graph 먼저, 이후 Vector 보충 | 순차 실행 |
| `parallel_all` | RDB + Vector + Graph 동시 | 병렬 실행 후 합산 |
| `clarify_or_top2_fanout` | 상위 2개 경로 병렬 실행 | 모호한 질의용 |

#### Intent Family -> Route 기본 매핑

| Intent Family | 기본 Route | 비고 |
|---------------|-----------|------|
| `structured_fact` | `sql_only` | RDB Source of Truth |
| `semantic_lookup` | `vector_only` | 설명서/문서 의미 검색 |
| `relational_reasoning` | `graph_only` | Lexical Graph 탐색 |
| `mixed_fact_plus_context` | `sql_then_vector` | RDB 우선 + 문서 보충 |
| `mixed_relation_plus_context` | `graph_then_vector` | 관계 탐색 + 문서 보충 |
| `mixed_full` | `parallel_all` | 모든 소스 병렬 |
| `ambiguous` | `clarify_or_top2_fanout` | 확신 낮을 때 |

### 2.2 기존 의도 유형과의 호환 매핑

기존 의도 유형은 새 체계의 서브타입으로 보존한다.

| 기존 의도 | Intent Family | Route |
|-----------|---------------|-------|
| `etf_fee` | `structured_fact` | `sql_only` |
| `etf_performance` | `structured_fact` | `sql_only` |
| `etf_nav` | `structured_fact` | `sql_only` |
| `etf_distribution` | `structured_fact` | `sql_only` |
| `etf_holdings` | `mixed_fact_plus_context` | `sql_then_vector` |
| `etf_overview` | `mixed_fact_plus_context` | `sql_then_vector` |
| `etf_comparison` | `mixed_full` | `parallel_all` |
| `etf_risk` | `mixed_fact_plus_context` | `sql_then_vector` |
| `etf_strategy` | `relational_reasoning` | `graph_only` |
| `etf_general` | `ambiguous` | `clarify_or_top2_fanout` |

---

## 3. Routing Decision Schema (라우팅 결정 스키마)

### 3.1 구조화된 라우팅 결정 객체

LLM이나 Semantic Router의 출력은 자연어가 아닌 **구조화된 JSON 객체**로 강제한다.

```json
{
  "intent_family": "mixed_fact_plus_context",
  "route": "sql_then_vector",
  "confidence": 0.87,
  "entities": [
    {"type": "product_name", "value": "TIGER 미국테크TOP10"}
  ],
  "needs": {
    "exact_value": true,
    "semantic_context": true,
    "relation_traversal": false
  },
  "constraints": {
    "time_sensitive": true,
    "must_show_evidence": true,
    "top_k": 5
  },
  "fallback": {
    "strategy": "top2_fanout",
    "secondary_route": "graph_then_vector"
  },
  "reason": "정확한 수치와 설명서 근거를 함께 요구함"
}
```

### 3.2 필드 정의

| 필드 | 타입 | 설명 |
|------|------|------|
| `intent_family` | IntentFamily enum | 질문 성격 분류 |
| `route` | RouteType enum | 실행 전략 |
| `confidence` | float (0.0~1.0) | 라우팅 확신도 |
| `entities` | list[Entity] | 추출된 핵심 엔티티 |
| `needs` | Needs | 어떤 retrieval capability가 필요한지 |
| `constraints` | Constraints | 시간성, 증거 필요 여부, top_k 등 |
| `fallback` | Fallback | 확신이 낮을 때 대안 경로 |
| `reason` | str | 라우팅 사유 (로깅/디버깅용) |

### 3.3 Needs 필드

질문이 요구하는 데이터 특성을 명시한다.

| 필드 | 설명 | 예시 |
|------|------|------|
| `exact_value` | 정확한 수치/팩트 필요 | 수수료율, 수익률, NAV |
| `semantic_context` | 문서 문맥/설명 필요 | 투자설명서 내용, 리스크 설명 |
| `relation_traversal` | 엔티티 간 관계 탐색 필요 | 운용사-ETF 관계, 벤치마크 추적 |

---

## 4. 다단계 라우팅 아키텍처

### 4.1 3계층 라우팅 파이프라인

기존의 "키워드 매칭 -> LLM 폴백" 2단계를 **3계층 라우팅**으로 재설계한다.

```
질의 입력
  -> [계층 1] Lightweight Signal Extraction (키워드 힌트 + 엔티티 추출)
  -> [계층 2] Semantic Router (임베딩 기반 route exemplar 매칭)
  -> [계층 3] Structured LLM Judge (confidence < threshold 시에만 호출)
  -> RoutingDecision 출력
```

#### 계층 1: Lightweight Signal Extraction (Fast, ~1ms)

기존 키워드 매칭을 "힌트 추출기"로 축소한다. 최종 결정자가 아니라, 후속 계층에 전달할 신호를 수집한다.

- **SQL 힌트**: "얼마", "몇 개", "상위", "이하", "비교", "정렬", "총보수", "AUM", "수익률"
- **Vector 힌트**: "설명서", "문장", "요약", "리스크", "근거", "찾아줘", "설명", "투자 포인트"
- **Graph 힌트**: "관계", "연결", "유사", "관련", "경로", "추적", "영향", "어떤 지수", "운용사"
- **엔티티 추출**: 기존 ETF 브랜드 패턴 + 한국어 조사 제거 유지

출력:
```python
{
    "sql_score": 2,
    "vector_score": 0,
    "graph_score": 1,
    "entities": [{"name": "TIGER 미국S&P500", "type": "product_name"}]
}
```

#### 계층 2: Semantic Router (Fast, ~5-10ms)

사용자 질의의 임베딩과 사전 정의된 route exemplar의 임베딩을 cosine similarity로 비교하여 route를 결정한다.

**요구사항**:
- 각 route에 대해 5~10개의 대표 질문(exemplar)을 사전 정의한다
- 질의 임베딩은 Stage 2에서 이미 생성한 벡터를 재사용한다
- Route exemplar 임베딩은 앱 시작 시 1회 계산하여 캐시한다
- Cosine similarity 상위 route를 후보로 선정한다
- Top-1 route의 similarity가 충분히 높으면 (>= threshold) 그 결과를 사용한다

**Route Exemplar 예시**:
```python
{
    "sql_only": [
        "TIGER 미국S&P500 수수료 얼마야?",
        "이 ETF 총보수비율 알려줘",
        "최근 1년 수익률은?",
        "기준가가 얼마야?",
        "배당금 얼마나 나왔어?",
    ],
    "vector_only": [
        "투자설명서에서 환헤지 전략 설명 찾아줘",
        "이 상품의 주요 리스크 요인 요약해줘",
        "운용전략을 설명서 기반으로 분석해줘",
    ],
    "graph_only": [
        "이 ETF가 추적하는 지수와 관련 상품 보여줘",
        "운용사별 ETF 연결 관계를 보여줘",
        "이 상품과 관련된 엔티티들의 관계를 탐색해줘",
    ],
    "sql_then_vector": [
        "총보수와 설명서상 위험요인을 같이 알려줘",
        "수수료 정보와 운용전략 근거를 함께 보여줘",
        "기본 정보와 투자 포인트를 종합해줘",
    ],
    "graph_then_vector": [
        "유사 ETF를 관계 기반으로 찾고 설명도 보여줘",
        "관련 종목 연결 구조와 투자 근거를 같이 분석",
    ],
    "parallel_all": [
        "이 상품의 수수료, 관계 구조, 투자설명서 내용까지 종합 분석",
        "정확한 속성과 연결 관계, 문서 근거를 모두 보여줘",
    ],
}
```

#### 계층 3: Structured LLM Judge (Slow, ~1-2s)

Semantic Router의 confidence가 낮을 때만 호출한다. Bedrock LLM에 **Structured JSON 출력**을 요청하여 최종 RoutingDecision을 결정한다.

**요구사항**:
- 계층 1의 힌트 점수와 계층 2의 상위 후보를 입력으로 받는다
- 출력은 RoutingDecision JSON 스키마를 강제한다
- LLM 호출 실패 시 계층 2의 결과 또는 rule-based fallback을 사용한다
- 모델: `INTENT_LLM` 환경변수 (미설정 시 `RESPONSE_LLM`)

### 4.2 Confidence 기반 실행 정책

라우팅 결정의 confidence에 따라 실행 방식을 분기한다.

| Confidence 구간 | 실행 방식 | 설명 |
|-----------------|----------|------|
| >= 0.85 | **Single Route** | 지정된 경로만 실행 |
| 0.65 ~ 0.84 | **Top-2 Fan-out** | 1순위 + fallback.secondary_route 병렬 실행 후 합산 |
| < 0.65 | **Safe Fallback** | `sql_then_vector` (보수적 경로) 또는 `parallel_all` |
| evidence conflict | **Verifier 재판단** | 숫자/관계/문서 충돌 시 재검증 |

---

## 5. Selective Retrieval (선택적 검색)

### 5.1 개념

모든 질의에 대해 모든 데이터 소스를 조회하는 대신, 라우팅 결정의 `needs` 필드에 따라 **필요한 소스만 선택적으로 조회**한다.

### 5.2 Needs -> 소스 매핑

| Needs 필드 | true일 때 조회 소스 |
|-----------|-------------------|
| `exact_value` | RDB |
| `semantic_context` | Vector DB (OpenSearch kNN) |
| `relation_traversal` | Graph DB (Neptune) |

### 5.3 기존 RetrievalPlan과의 관계

기존 `RetrievalPlan` enum은 새로운 `RouteType`으로 확장/대체한다. 기존 파이프라인(Stage 4 MultiSearcher, Stage 5 ResultFusioner)은 새 RouteType에 맞게 수정한다.

| 기존 RetrievalPlan | 새 RouteType | 변경 사항 |
|-------------------|-------------|----------|
| `RDB_ONLY` | `sql_only` | 동일 의미 |
| `RDB_FIRST` | `sql_then_vector` | RDB 후 Vector 보충으로 명확화 |
| `KEYWORD` | (제거) | `vector_only` 또는 `sql_then_vector`로 흡수 |
| `VECTOR` | `vector_only` | 동일 의미 |
| `GRAPH` | `graph_only` | 동일 의미 |
| `HYBRID` | `parallel_all` | 명확한 병렬 실행으로 재정의 |
| (신규) | `graph_then_vector` | 관계 탐색 후 문서 보충 |
| (신규) | `clarify_or_top2_fanout` | 모호 질의용 |

---

## 6. 데이터 모델 변경

### 6.1 신규/변경 모델

#### IntentFamily (신규 Enum)
```python
class IntentFamily(str, Enum):
    STRUCTURED_FACT = "structured_fact"
    SEMANTIC_LOOKUP = "semantic_lookup"
    RELATIONAL_REASONING = "relational_reasoning"
    MIXED_FACT_PLUS_CONTEXT = "mixed_fact_plus_context"
    MIXED_RELATION_PLUS_CONTEXT = "mixed_relation_plus_context"
    MIXED_FULL = "mixed_full"
    AMBIGUOUS = "ambiguous"
```

#### RouteType (신규 Enum, 기존 RetrievalPlan 대체)
```python
class RouteType(str, Enum):
    SQL_ONLY = "sql_only"
    VECTOR_ONLY = "vector_only"
    GRAPH_ONLY = "graph_only"
    SQL_THEN_VECTOR = "sql_then_vector"
    GRAPH_THEN_VECTOR = "graph_then_vector"
    PARALLEL_ALL = "parallel_all"
    CLARIFY_OR_TOP2_FANOUT = "clarify_or_top2_fanout"
```

#### Needs (신규 모델)
```python
class Needs(BaseModel):
    exact_value: bool = False
    semantic_context: bool = False
    relation_traversal: bool = False
```

#### Fallback (신규 모델)
```python
class Fallback(BaseModel):
    strategy: str = "none"  # none | top2_fanout | safe_fallback
    secondary_route: RouteType | None = None
```

#### RoutingDecision (신규 모델)
```python
class RoutingDecision(BaseModel):
    intent_family: IntentFamily
    route: RouteType
    confidence: float
    entities: list[Entity]
    needs: Needs
    fallback: Fallback
    reason: str
```

#### Intent (기존 모델 확장)
```python
class Intent(BaseModel):
    type: str = "etf_general"           # 기존 세부 의도 유형 (하위 호환)
    intent_family: IntentFamily          # 신규: 질문 성격 분류
    confidence: float = 0.0
    original_query: str = ""
    domains: list[str]
    entities: list[Entity]
    complexity: str = "simple"
    is_cross_domain: bool = False
    retrieval_plan: RetrievalPlan        # 기존 유지 (하위 호환)
    routing_decision: RoutingDecision    # 신규: 구조화된 라우팅 결정
```

---

## 7. Semantic Router 상세

### 7.1 Route Exemplar 관리

- Exemplar는 JSON 파일(`data/route_exemplars.json`)로 관리한다
- 각 route에 최소 5개, 최대 20개의 대표 질문을 등록한다
- Exemplar는 지속적으로 추가/수정할 수 있어야 한다
- 앱 시작 시 모든 exemplar의 임베딩을 사전 계산하여 메모리에 캐시한다

### 7.2 매칭 로직

1. 사용자 질의 임베딩 벡터(Stage 2에서 생성)와 모든 exemplar 임베딩의 cosine similarity를 계산한다
2. 각 route별로 최고 similarity를 해당 route의 점수로 사용한다
3. 최고 점수 route를 1순위 후보, 차점 route를 2순위 후보로 선정한다
4. 1순위 점수가 `SEMANTIC_ROUTER_THRESHOLD` (기본 0.82) 이상이면 해당 route를 채택한다
5. 미달 시 계층 3(LLM Judge)으로 넘긴다

### 7.3 설정

| 환경변수 | 타입 | 설명 | 기본값 |
|----------|------|------|--------|
| `SEMANTIC_ROUTER_THRESHOLD` | float | Semantic Router 채택 임계값 | 0.82 |
| `CONFIDENCE_HIGH_THRESHOLD` | float | Single Route 실행 임계값 | 0.85 |
| `CONFIDENCE_LOW_THRESHOLD` | float | Safe Fallback 진입 임계값 | 0.65 |

---

## 8. 평가 지표

### 8.1 라우팅 품질 지표

기존 "전체 정확도 90%" 외에 라우팅 자체의 품질을 별도 측정한다.

| 지표 | 설명 | 목표 |
|------|------|------|
| **Route Accuracy** | 정답 route를 맞춘 비율 | >= 85% |
| **Top-2 Route Recall** | 정답 route가 상위 2개 후보에 포함된 비율 | >= 95% |
| **Wrong-tool Rate** | SQL 질문을 Graph로 보내는 등 명백한 오분류 비율 | <= 5% |
| **Abstention Quality** | 모호한 질의에서 fan-out/재판단으로 올바르게 넘긴 비율 | >= 80% |
| **Latency** (routing only) | 라우팅 결정 소요시간 (p95) | <= 200ms (LLM 미사용 시) |
| **Cost per Query** | 질의당 평균 LLM 호출 비용 | LLM Judge 호출률 30% 이하 |

### 8.2 평가 데이터셋

- 최소 200개 질의에 대해 정답 `intent_family`, `route`, `entities`를 라벨링한다
- 도메인별(ETF/펀드/채권), 난이도별(단순/복합/모호) 균형 배분
- RDB vs Graph/Vector 충돌 시나리오 포함
- Confusion matrix로 route 간 오분류 패턴 분석

---

## 9. 영향 범위

### 9.1 변경되는 컴포넌트

| 컴포넌트 | 변경 내용 |
|----------|----------|
| `models/intent.py` | IntentFamily, RouteType, Needs, Fallback, RoutingDecision 모델 추가. Intent 모델 확장 |
| `pipeline/intent_classifier.py` | 3계층 라우팅 로직으로 전면 재작성 |
| `pipeline/multi_searcher.py` | RouteType에 따른 소스 선택 로직 수정. 실행된 SQL/Vector/BM25/Cypher 쿼리 캡처 |
| `pipeline/orchestrator.py` | RoutingDecision 기반 evidence 출력 업데이트, confidence 기반 실행 분기, Stage 4 쿼리 evidence 포함 |
| `models/search.py` | `ExecutedQuery` 모델 추가, `SearchResult`에 `executed_queries` 필드 추가 |
| `agents/tools/tool_factory.py` | Agent 도구(query_rdb, search_vectors, search_keywords)에서 실행된 쿼리 캡처 |
| `frontend/components/graph/query-viewer.tsx` | Queries 탭: Cypher 전용 → SQL/Vector kNN/BM25/Cypher 전체 쿼리 타입 지원 |
| `data/route_exemplars.json` | 신규: Route exemplar 정의 파일 |
| `config.py` | 신규 환경변수 추가 (SEMANTIC_ROUTER_THRESHOLD 등) |
| `frontend/components/graph/pipeline-explorer.tsx` | IntentEvidence 컴포넌트 수정: Route 뱃지, Confidence 바, Needs/Fallback 시각화 |
| `agents/etf_agent.py` | Route-aware 에이전트 프롬프트: 라우팅 결정(route, needs)을 프롬프트에 전달, RouteType별 도구 선택 가이드 |

### 9.2 변경되지 않는 컴포넌트

| 컴포넌트 | 이유 |
|----------|------|
| Stage 0 (Security Filter) | 의도 분류와 무관 |
| Stage 1 (Glossary Expander) | 의도 분류와 무관 |
| Stage 2 (Embedding) | 벡터 생성은 기존과 동일, semantic router에서 재사용 |
| Stage 5 (Result Fusioner) | RouteType 기반으로 입력이 바뀌지만 fusion 로직 자체는 유지 |
| Stage 7~9 | 정제, 생성, 검증은 변경 불필요 |
| Frontend | Pipeline Explorer의 Intent+Routing evidence 표시 확장 필요 (아래 Section 10 참조) |

---

## 10. Frontend Intent Routing 시각화

### 10.1 현황 및 목표

현재 Pipeline Explorer의 `IntentEvidence` 컴포넌트는 기존 필드(`intent_type`, `retrieval_plan`, `routing_reason`)만 표시한다.
3계층 라우팅에서 추가된 `intent_family`, `route`, `needs`, `fallback`, `classification_method`, `confidence` 등의 핵심 정보가 UI에 노출되지 않는다.

**목표**: Pipeline Explorer의 Intent+Routing 단계를 클릭했을 때, 3계층 라우팅 결정 과정과 결과를 직관적으로 확인할 수 있도록 한다.

### 10.2 UI 표시 항목

#### 10.2.1 Routing Decision 카드 (신규 EvidenceSection)

기존 "Routing Decision" 섹션을 3계층 라우팅 결과 전체를 표시하는 카드로 교체한다.

| 표시 항목 | 소스 필드 | 표시 형태 |
|-----------|-----------|-----------|
| Route | `evidence.route` | 컬러 뱃지 (RouteType별 색상 구분) |
| Intent Family | `evidence.intent_family` | 텍스트 뱃지 |
| Confidence | `evidence.confidence` | 퍼센트 텍스트 + 프로그레스 바 (색상: >=85% green, 65-84% amber, <65% red) |
| Classification Method | `evidence.classification_method` | 뱃지 (`semantic_router` / `llm_judge` / `rule_fallback`) |
| Routing Reason | `evidence.routing_reason` | 텍스트 |

#### 10.2.2 Needs 표시 (신규 EvidenceSection)

`needs` 객체의 3개 boolean 필드를 시각적으로 표시한다.

| 필드 | true일 때 표시 | 아이콘/색상 |
|------|---------------|------------|
| `exact_value` | "RDB 정형 데이터" | blue 뱃지 |
| `semantic_context` | "Vector 문서 검색" | purple 뱃지 |
| `relation_traversal` | "Graph 관계 탐색" | amber 뱃지 |

`needs`의 모든 값이 false이면 해당 섹션을 숨긴다.

#### 10.2.3 Fallback 전략 표시 (신규 EvidenceSection)

`fallback.strategy`가 `"none"`이 아닐 때만 표시한다.

| 표시 항목 | 소스 필드 | 표시 형태 |
|-----------|-----------|-----------|
| Fallback Strategy | `fallback.strategy` | 뱃지 (`top2_fanout` = amber, `safe_fallback` = red) |
| Secondary Route | `fallback.secondary_route` | RouteType 뱃지 |

#### 10.2.4 Route 뱃지 색상 규칙

| RouteType | 색상 | 의미 |
|-----------|------|------|
| `sql_only` | blue | RDB 단독 |
| `vector_only` | purple | Vector 단독 |
| `graph_only` | amber | Graph 단독 |
| `sql_then_vector` | teal | RDB + Vector 혼합 |
| `graph_then_vector` | orange | Graph + Vector 혼합 |
| `parallel_all` | indigo | 전체 병렬 |
| `clarify_or_top2_fanout` | red | 모호/팬아웃 |

#### 10.2.5 Pipeline Track의 Stage 4 detail 업데이트

현재 Stage 3(Intent+Routing) 칩의 detail 텍스트가 `"route=sql_only, family=structured_fact, conf=1.00, plan=RDB_ONLY"` 형태로 표시된다. 이것은 backend에서 이미 전송되고 있으므로 추가 변경 불필요.

### 10.3 변경 대상 파일

| 파일 | 변경 내용 |
|------|-----------|
| `frontend/components/graph/pipeline-explorer.tsx` | `IntentEvidence` 컴포넌트 수정: Routing Decision 카드, Needs 표시, Fallback 전략, Route 뱃지 색상 추가 |

### 10.4 변경하지 않는 것

- Backend SSE evidence 구조 (이미 Phase 3에서 `intent_family`, `route`, `needs`, `fallback`, `classification_method` 필드가 포함됨)
- 다른 Stage의 Evidence 컴포넌트 (Security, Glossary, Embedding 등)
- 전체 레이아웃, 탭 구조, 그래프 시각화

---

## 11. Route-aware 파이프라인 실행 최적화

### 11.1 Empty-result Fallback (빈 결과 폴백)

단일 소스 route(`sql_only`, `vector_only`, `graph_only`)에서 검색 결과가 0건인 경우, 다른 소스로 검색을 확장하여 빈 응답을 방지한다.

#### 동작 규칙

| 원래 Route | 결과 0건 시 추가 조회 소스 |
|------------|--------------------------|
| `sql_only` | Vector DB + Keyword 검색 |
| `graph_only` | Vector DB + Keyword 검색 |
| `vector_only` | RDB 검색 |

#### 실행 위치

Orchestrator Stage 4 (Multi-Search) 완료 직후, Stage 5 (Result Fusion) 이전에 실행한다.

```
Stage 4 (Multi-Search)
  → [Stage 4.5] Empty-result Fallback (조건부)
Stage 5 (Result Fusion)
```

#### 3단계 Graceful Degradation

단일 소스 route에서의 실패를 3단계로 복구한다:

1. **1차**: 지정된 route의 primary 소스만 검색
2. **2차 (empty-result fallback)**: 결과 0건이면 다른 소스로 확장 검색
3. **3차 (agent fallback)**: 확장 검색에도 결과 0건이면 Agent가 자율적으로 도구를 사용

### 11.2 Route-aware Agent Skip (조건부 에이전트 스킵)

높은 확신도의 단일 소스 route에서 검색 데이터가 충분히 확보된 경우, Agent 실행을 건너뛰어 불필요한 LLM 호출과 잘못된 도구 사용을 방지한다.

#### 스킵 조건

Agent 실행을 건너뛰려면 **모든 조건을 만족**해야 한다:

| 조건 | 설명 |
|------|------|
| `routing_decision is not None` | 3계층 라우팅이 정상 동작 |
| `confidence >= CONFIDENCE_HIGH_THRESHOLD` (0.85) | 높은 확신도 |
| `route ∈ {sql_only, vector_only, graph_only}` | 단일 소스 route |
| 검색 데이터 존재 | RDB/Vector/Keyword/Graph 중 1개 이상 결과 있음 |

#### 스킵하지 않는 경우

- 복합 route (`sql_then_vector`, `graph_then_vector`, `parallel_all`, `clarify_or_top2_fanout`)
- 단일 소스 route이지만 confidence < 0.85
- 단일 소스 route이지만 검색 결과 0건 (empty-result fallback 후에도)
- `routing_decision`이 없는 경우 (하위 호환 모드)

### 11.3 Route-aware Agent Prompt (라우팅 기반 에이전트 프롬프트)

Agent가 실행될 때, 라우팅 결정(route, needs)을 에이전트 프롬프트에 전달하여 불필요한 도구 호출을 방지한다.

#### 프롬프트에 추가되는 정보

1. **Route 정보**: `sql_only`, `vector_only` 등 현재 route
2. **Confidence**: 라우팅 확신도
3. **Needs 정보**: 필요한 데이터 소스 (RDB/Vector/Graph)
4. **Per-route 도구 가이드**: route별 사용해야 할/사용하지 않아야 할 도구 명시

#### RouteType별 도구 가이드

| Route | 도구 가이드 |
|-------|-----------|
| `sql_only` | `query_rdb`만 사용. Graph/Vector 불필요 |
| `vector_only` | `search_vectors`, `search_keywords` 사용. RDB/Graph 불필요 |
| `graph_only` | `traverse_graph` 사용. RDB/Vector 불필요 |
| `sql_then_vector` | `query_rdb` 우선, 추가 문맥 필요 시 `search_vectors` |
| `graph_then_vector` | `traverse_graph` 우선, 추가 문맥 필요 시 `search_vectors` |
| `parallel_all` / `clarify_or_top2_fanout` | 적절한 도구를 자율적으로 선택 |

---

## 12. Query Observability (쿼리 관측성)

### 12.1 개념

파이프라인에서 실행되는 모든 쿼리(SQL, Vector kNN, BM25 Keyword, Cypher)를 캡처하여 UI에서 확인할 수 있도록 한다. 기존에는 Agent의 Cypher 쿼리만 표시되었으나, Stage 4(Multi-Search)와 Agent의 모든 쿼리 타입을 추적한다.

### 12.2 쿼리 캡처 지점

| 캡처 지점 | 쿼리 타입 | 캡처 방법 |
|-----------|----------|----------|
| Stage 4: `MultiSearcher._search_rdb()` | SQL | 실행된 SQL 텍스트 + 파라미터 |
| Stage 4: `MultiSearcher._search_vector()` | Vector kNN | 인덱스명, k값, 벡터 차원 |
| Stage 4: `MultiSearcher._search_keyword()` | BM25 Keyword | 인덱스명, 쿼리 텍스트, size |
| Stage 4: `MultiSearcher._search_graph()` | Cypher | Cypher 템플릿 + 파라미터 치환 |
| Stage 6: Agent `query_rdb_tool` | SQL | `[SQL]` 접두사 태깅 |
| Stage 6: Agent `traverse_graph_tool` | Cypher | 기존 Cypher 캡처 유지 |
| Stage 6: Agent `search_vectors_tool` | Vector kNN | `[Vector kNN]` 접두사 태깅 |
| Stage 6: Agent `search_keywords_tool` | BM25 | `[BM25 Keyword]` 접두사 태깅 |

### 12.3 데이터 모델

```python
class ExecutedQuery(BaseModel):
    query_type: str  # "sql" | "cypher" | "vector_knn" | "bm25_keyword"
    query_text: str
    source: str = ""  # 테이블/인덱스명
    params: dict[str, Any] = Field(default_factory=dict)
```

`SearchResult` 모델에 `executed_queries: list[ExecutedQuery]` 필드를 추가한다.

### 12.4 Evidence 및 Done 이벤트 포함

- **Stage 4 evidence**: `executed_queries` 리스트에 `{type, query, source}` 객체 포함
- **Stage 6 evidence**: 기존 `executed_queries` 문자열 리스트에 타입 접두사(`[SQL]`, `[Vector kNN]`, `[BM25]`) 추가
- **Done 이벤트**: Stage 4 쿼리 + Stage 6 Agent 쿼리를 병합하여 `executed_queries` 리스트로 전달

### 12.5 Frontend 표시

#### Queries 탭 (`query-viewer.tsx`)

| 쿼리 타입 | 접두사 태그 | 뱃지 색상 | 포맷터 |
|-----------|-----------|----------|--------|
| SQL | `[SQL]` | blue | SQL 키워드 줄바꿈 |
| Cypher | `[Cypher]` 또는 MATCH 포함 | purple | Cypher 키워드 줄바꿈 |
| Vector kNN | `[Vector kNN]` | teal | 원본 유지 |
| BM25 Keyword | `[BM25]` | amber | 원본 유지 |

- 쿼리 타입 자동 감지 (접두사 태그 기반)
- 타입별 건수 요약 표시
- Agent 스킵 시에도 Stage 4 쿼리가 표시됨

#### Pipeline Explorer (`pipeline-explorer.tsx`)

- **SearchEvidence**: "Executed Queries" 섹션 추가, 타입별 색상 뱃지와 쿼리 텍스트 표시
- **AgentEvidence**: "Cypher Queries" → "Executed Queries"로 변경, 타입별 색상 구분

---

## 13. Acceptance Criteria

---

### AC-IR01: 데이터 모델 및 하위 호환

- [ ] `IntentFamily` enum이 7개 값(`structured_fact`, `semantic_lookup`, `relational_reasoning`, `mixed_fact_plus_context`, `mixed_relation_plus_context`, `mixed_full`, `ambiguous`)을 포함한다
- [ ] `RouteType` enum이 7개 값(`sql_only`, `vector_only`, `graph_only`, `sql_then_vector`, `graph_then_vector`, `parallel_all`, `clarify_or_top2_fanout`)을 포함한다
- [ ] `RoutingDecision` 모델에 `intent_family`, `route`, `confidence`, `entities`, `needs`, `fallback`, `reason` 필드가 포함된다
- [ ] `Needs` 모델에 `exact_value`, `semantic_context`, `relation_traversal` boolean 필드가 포함된다
- [ ] `Fallback` 모델에 `strategy`(`none`/`top2_fanout`/`safe_fallback`), `secondary_route` 필드가 포함된다
- [ ] 기존 `RetrievalPlan` enum이 그대로 유지되어 하위 호환된다
- [ ] 기존 `Intent` 모델의 `type`, `retrieval_plan` 필드가 유지되어 기존 파이프라인 코드가 수정 없이 동작한다
- [ ] `Intent` 모델에 `intent_family`, `routing_decision` 필드가 추가된다
- [ ] `RouteType` -> `RetrievalPlan` 변환 매핑이 정확하게 동작한다 (예: `sql_only` -> `RDB_ONLY`, `parallel_all` -> `HYBRID`)

---

### AC-IR02: Route Exemplar 관리

- [ ] Route exemplar가 외부 JSON 파일(`data/route_exemplars.json`)로 관리된다
- [ ] 각 route에 최소 5개 이상의 대표 질문이 등록되어 있다
- [ ] 7개 route(`sql_only` ~ `clarify_or_top2_fanout`) 모두에 exemplar가 존재한다
- [ ] JSON 파일 추가/수정만으로 exemplar를 변경할 수 있다 (코드 변경 불필요)
- [ ] 앱 시작 시 모든 exemplar의 임베딩 벡터가 사전 계산되어 메모리에 캐시된다
- [ ] Exemplar 임베딩 사전 계산이 실패해도 앱 시작이 중단되지 않는다 (Graceful Degradation)

---

### AC-IR03: 계층 1 -- Lightweight Signal Extraction

- [ ] SQL 힌트 키워드("얼마", "수수료", "수익률", "기준가", "AUM" 등) 감지가 정상 동작한다
- [ ] Vector 힌트 키워드("설명서", "요약", "리스크", "근거", "전략" 등) 감지가 정상 동작한다
- [ ] Graph 힌트 키워드("관계", "연결", "유사", "관련", "벤치마크" 등) 감지가 정상 동작한다
- [ ] 힌트 점수(`sql_score`, `vector_score`, `graph_score`)가 정수로 반환된다
- [ ] 힌트 추출 latency가 1ms 이하이다
- [ ] 엔티티 추출(ETF 브랜드 패턴 + 한국어 조사 제거)이 기존과 동일하게 동작한다

---

### AC-IR04: 계층 2 -- Semantic Router

- [ ] 사용자 질의와 각 route의 exemplar 간 cosine similarity가 계산된다
- [ ] 각 route별 최고 similarity 점수가 해당 route의 대표 점수로 사용된다 (max pooling)
- [ ] 상위 1순위, 2순위 route와 해당 점수가 반환된다
- [ ] Stage 2에서 이미 생성한 임베딩 벡터를 재사용한다 (추가 임베딩 API 호출 없음)
- [ ] Semantic Router의 추가 latency가 10ms 이하이다 (cosine similarity 계산만)
- [ ] Top-1 route의 similarity가 `SEMANTIC_ROUTER_THRESHOLD`(기본 0.82) 이상이면 해당 route가 채택된다
- [ ] Top-1 similarity가 임계값 미만이면 계층 3(LLM Judge)으로 넘어간다
- [ ] Semantic Router만으로 처리되는 질의가 전체의 70% 이상이다

**시나리오별 검증**:
- [ ] "TIGER 미국S&P500 수수료 얼마야?" -> `sql_only` (높은 confidence)
- [ ] "투자설명서에서 리스크 요인 찾아줘" -> `vector_only` (높은 confidence)
- [ ] "이 ETF가 추적하는 지수 연결 관계 보여줘" -> `graph_only` (높은 confidence)
- [ ] "총보수와 설명서상 리스크를 같이 알려줘" -> `sql_then_vector` (높은 confidence)
- [ ] "이 상품 괜찮아?" -> `clarify_or_top2_fanout` 또는 낮은 confidence

---

### AC-IR05: 계층 3 -- Structured LLM Judge

- [ ] LLM은 Semantic Router confidence가 `SEMANTIC_ROUTER_THRESHOLD` 미만일 때만 호출된다
- [ ] LLM에 계층 1의 힌트 점수와 계층 2의 상위 후보가 컨텍스트로 전달된다
- [ ] LLM 출력이 `RoutingDecision` JSON 스키마를 준수하도록 시스템 프롬프트에서 강제된다
- [ ] LLM 응답에서 JSON을 파싱하고 `RoutingDecision` 모델로 검증(validation)된다
- [ ] JSON 파싱 실패 시 markdown 코드 블록(`\`\`\`json ... \`\`\``) 내 JSON을 재시도한다
- [ ] `intent_family` 값이 유효한 `IntentFamily` enum이 아니면 `ambiguous`로 폴백한다
- [ ] `route` 값이 유효한 `RouteType` enum이 아니면 `parallel_all`로 폴백한다
- [ ] LLM 호출 자체가 실패(타임아웃, 에러)하면 rule-based fallback이 동작한다
- [ ] LLM 모델은 `INTENT_LLM` 환경변수로 설정 가능하며, 미설정 시 `RESPONSE_LLM`을 사용한다
- [ ] LLM Judge 호출 시에도 전체 Stage 3 latency가 3초 이하이다

---

### AC-IR06: Rule-based Fallback

- [ ] Semantic Router와 LLM Judge 모두 사용 불가능할 때 rule-based fallback이 동작한다
- [ ] 힌트 점수 기반으로 합리적인 route가 결정된다:
  - [ ] sql_score만 양수 -> `sql_only`
  - [ ] vector_score만 양수 -> `vector_only`
  - [ ] graph_score만 양수 -> `graph_only`
  - [ ] sql + vector 양수 -> `sql_then_vector`
  - [ ] graph + vector 양수 -> `graph_then_vector`
  - [ ] 모두 양수 -> `parallel_all`
  - [ ] 모두 0 -> `clarify_or_top2_fanout`
- [ ] Rule fallback의 confidence가 적절하게 낮게(0.45~0.75) 설정된다
- [ ] 모든 경우에 대해 예외 없이 `RoutingDecision`이 반환된다 (null 불가)

---

### AC-IR07: Confidence 기반 실행 정책

- [ ] `confidence >= CONFIDENCE_HIGH_THRESHOLD`(기본 0.85)이면 단일 route만 실행된다
  - [ ] `fallback.strategy`가 `"none"`으로 설정된다
- [ ] `CONFIDENCE_LOW_THRESHOLD <= confidence < CONFIDENCE_HIGH_THRESHOLD`(기본 0.65~0.85)이면 top-2 fan-out이 실행된다
  - [ ] `fallback.strategy`가 `"top2_fanout"`으로 설정된다
  - [ ] `fallback.secondary_route`에 2순위 route가 지정된다
- [ ] `confidence < CONFIDENCE_LOW_THRESHOLD`(기본 0.65)이면 safe fallback이 실행된다
  - [ ] `fallback.strategy`가 `"safe_fallback"`으로 설정된다
  - [ ] `fallback.secondary_route`가 `sql_then_vector`(보수적 경로)로 설정된다
- [ ] confidence threshold 값이 환경변수(`CONFIDENCE_HIGH_THRESHOLD`, `CONFIDENCE_LOW_THRESHOLD`)로 조정 가능하다

---

### AC-IR08: 선택적 검색 (Selective Retrieval)

- [ ] `sql_only` route에서 Vector DB / Graph DB 조회가 발생하지 않는다
- [ ] `vector_only` route에서 RDB / Graph DB 조회가 발생하지 않는다
- [ ] `graph_only` route에서 RDB / Vector DB 조회가 발생하지 않는다
- [ ] `sql_then_vector` route에서 Graph DB 조회가 발생하지 않는다
- [ ] `graph_then_vector` route에서 RDB 조회가 발생하지 않는다
- [ ] `parallel_all` route에서 RDB, Vector DB, Graph DB 모두 조회된다
- [ ] `clarify_or_top2_fanout` route에서 모든 소스가 조회된다 (보수적 실행)
- [ ] top-2 fan-out 시 primary route의 소스 + secondary route의 소스가 모두 조회된다
- [ ] `RoutingDecision`이 없는 경우(하위 호환) 기존 `RetrievalPlan` 기반 로직이 동작한다

---

### AC-IR09: 파이프라인 통합 (Pipeline Integration)

- [ ] Stage 3(Intent + Routing)의 evidence에 다음 필드가 포함된다:
  - [ ] `intent_family`: 질문 성격 분류 (IntentFamily enum 값)
  - [ ] `route`: 실행 전략 (RouteType enum 값)
  - [ ] `confidence`: 라우팅 확신도
  - [ ] `needs`: 필요한 retrieval capability (exact_value/semantic_context/relation_traversal)
  - [ ] `fallback`: 대안 경로 전략 및 secondary route
  - [ ] `classification_method`: 분류에 사용된 계층 (`semantic_router` / `llm_judge` / `rule_fallback`)
  - [ ] `semantic_scores`: route별 cosine similarity 점수 (디버깅용)
  - [ ] `routing_reason`: 라우팅 결정 사유
- [ ] Stage 4(Multi-Search)의 evidence에 실제 조회된 소스 목록이 route와 일치함이 확인된다
- [ ] Stage 0~2, Stage 5~9의 동작이 기존과 동일하다 (회귀 없음)
- [ ] SSE 스트리밍 이벤트 순서가 기존과 동일하다
- [ ] Frontend Pipeline Explorer에서 신규 evidence 필드가 표시된다

---

### AC-IR14: Frontend Intent Routing 시각화

- [ ] Pipeline Explorer의 Intent+Routing 단계 클릭 시 **Routing Decision** 섹션이 표시된다
  - [ ] `route` 값이 RouteType별 색상 뱃지로 표시된다 (sql_only=blue, vector_only=purple, graph_only=amber 등)
  - [ ] `intent_family` 값이 텍스트 뱃지로 표시된다
  - [ ] `confidence` 값이 퍼센트 텍스트 + 프로그레스 바로 표시된다
    - [ ] >= 85%이면 green, 65-84%이면 amber, < 65%이면 red
  - [ ] `classification_method`가 뱃지로 표시된다 (`semantic_router` / `llm_judge` / `rule_fallback`)
  - [ ] `routing_reason`이 텍스트로 표시된다
- [ ] **Needs** 섹션이 표시된다
  - [ ] `exact_value=true`이면 "RDB 정형 데이터" 뱃지가 표시된다
  - [ ] `semantic_context=true`이면 "Vector 문서 검색" 뱃지가 표시된다
  - [ ] `relation_traversal=true`이면 "Graph 관계 탐색" 뱃지가 표시된다
  - [ ] 모든 값이 false이면 Needs 섹션이 숨겨진다
- [ ] **Fallback** 섹션이 `strategy !== "none"`일 때만 표시된다
  - [ ] `top2_fanout`이면 amber 뱃지, `safe_fallback`이면 red 뱃지로 표시된다
  - [ ] `secondary_route`가 RouteType 뱃지로 표시된다
- [ ] 기존 Intent Classification 섹션(intent_type, 매칭 키워드)과 Entity Extraction 섹션이 유지된다
- [ ] Backend SSE evidence 구조 변경 없이 기존 전송 데이터만으로 동작한다

---

### AC-IR10: 성능 (Performance)

- [ ] 계층 1(Hint Extraction) latency <= 1ms
- [ ] 계층 2(Semantic Router) latency <= 10ms (cosine similarity 계산)
- [ ] 계층 3(LLM Judge) latency <= 3s (LLM 호출 포함)
- [ ] Semantic Router exemplar 임베딩 사전 계산 시간 <= 30s (앱 시작 시 1회)
- [ ] Semantic Router 메모리 사용량: exemplar 수 * 1024 * 4 bytes 이하
- [ ] LLM Judge 호출률 <= 30% (전체 질의 대비)

---

### AC-IR11: 라우팅 품질 (Routing Quality)

- [ ] **Route Accuracy >= 85%**: 평가 데이터셋에서 정답 route를 맞춘 비율
- [ ] **Top-2 Route Recall >= 95%**: 정답 route가 상위 2개 후보에 포함된 비율
- [ ] **Wrong-tool Rate <= 5%**: 명백한 오분류 비율 (SQL 질문을 Graph로 보내는 등)
- [ ] **Abstention Quality >= 80%**: 모호한 질의에서 fan-out/재판단으로 올바르게 넘긴 비율

**시나리오별 E2E 검증**:
- [ ] "TIGER 미국S&P500 수수료 얼마?" -> `sql_only` -> RDB만 조회 -> 정확한 수수료 답변
- [ ] "투자설명서에서 환헤지 전략 설명 찾아줘" -> `vector_only` -> Vector만 조회 -> 문서 기반 답변
- [ ] "이 ETF가 추적하는 지수 관계 보여줘" -> `graph_only` -> Graph만 조회 -> 관계 기반 답변
- [ ] "총보수와 리스크를 같이 알려줘" -> `sql_then_vector` -> RDB + Vector 조회 -> 복합 답변
- [ ] "TIGER vs KODEX 전체 비교 분석" -> `parallel_all` -> 모든 소스 조회 -> 종합 답변
- [ ] "이 상품 괜찮아?" -> 낮은 confidence -> fan-out 또는 safe fallback -> 보수적 답변

---

### AC-IR12: 평가 데이터셋 및 지속적 개선

- [ ] 최소 200개 질의로 구성된 라우팅 평가 데이터셋이 존재한다
- [ ] 각 질의에 `expected_intent_family`, `expected_route`, `expected_entities`가 라벨링되어 있다
- [ ] 도메인별(ETF/펀드/채권), 난이도별(basic/intermediate/advanced) 균형 배분이다
- [ ] 각 route에 대해 최소 20개 이상의 테스트 질의가 포함된다
- [ ] RDB vs Graph/Vector 충돌 시나리오가 포함된다
- [ ] 평가 스크립트가 Route Accuracy, Top-2 Recall, Wrong-tool Rate, Confusion Matrix를 자동 산출한다
- [ ] 평가 스크립트 실행 결과가 JSON 리포트로 출력된다

---

### AC-IR13: 에러 복원 (Error Resilience)

- [ ] Semantic Router 초기화 실패 시 LLM Judge + Rule fallback으로 정상 동작한다
- [ ] LLM Judge 호출 실패(타임아웃, 에러) 시 Rule fallback으로 정상 동작한다
- [ ] LLM JSON 파싱 실패 시 Rule fallback으로 정상 동작한다
- [ ] Route exemplar JSON 파일이 없거나 비어 있어도 앱이 시작된다 (Rule fallback 모드)
- [ ] 모든 실패 경로에서 최종적으로 유효한 `Intent` + `RoutingDecision`이 반환된다
- [ ] 에러 발생 시 로그에 원인과 fallback 경로가 기록된다

---

### AC-IR15: Empty-result Fallback 및 Route-aware Agent 실행

**Empty-result Fallback**:
- [ ] `sql_only` route에서 RDB 결과 0건이면 Vector + Keyword로 확장 검색된다
- [ ] `graph_only` route에서 Graph 결과 0건이면 Vector + Keyword로 확장 검색된다
- [ ] `vector_only` route에서 Vector 결과 0건이면 RDB로 확장 검색된다
- [ ] 복합 route(`sql_then_vector` 등)에서는 empty-result fallback이 발동하지 않는다
- [ ] 확장 검색에도 결과 0건이면 Agent가 정상 실행된다 (agent fallback)

**Route-aware Agent Skip**:
- [ ] `confidence >= 0.85` + 단일 소스 route + 검색 데이터 있음 → Agent 실행 스킵
- [ ] `confidence >= 0.85` + 단일 소스 route + 검색 데이터 없음 → Agent 정상 실행
- [ ] `confidence < 0.85` → Agent 정상 실행 (route 무관)
- [ ] 복합 route → Agent 정상 실행 (confidence 무관)
- [ ] `routing_decision` 없음 (하위 호환) → Agent 정상 실행

**Route-aware Agent Prompt**:
- [ ] Agent 프롬프트에 `routing_decision`의 route, confidence, needs 정보가 포함된다
- [ ] `sql_only` route일 때 Agent에 "query_rdb만 사용" 가이드가 전달된다
- [ ] `vector_only` route일 때 Agent에 "search_vectors, search_keywords 사용" 가이드가 전달된다
- [ ] `graph_only` route일 때 Agent에 "traverse_graph 사용" 가이드가 전달된다
- [ ] `sql_then_vector` route일 때 "query_rdb 우선, 추가 시 search_vectors" 가이드가 전달된다
- [ ] `graph_then_vector` route일 때 "traverse_graph 우선, 추가 시 search_vectors" 가이드가 전달된다

---

### AC-IR16: Query Observability (쿼리 관측성)

**쿼리 캡처**:
- [ ] Stage 4 `MultiSearcher`에서 실행된 SQL, Vector kNN, BM25 Keyword, Cypher 쿼리가 `ExecutedQuery` 모델로 캡처된다
- [ ] `ExecutedQuery` 모델에 `query_type`, `query_text`, `source`, `params` 필드가 포함된다
- [ ] `SearchResult` 모델에 `executed_queries: list[ExecutedQuery]` 필드가 추가된다
- [ ] Stage 6 Agent 도구(`query_rdb`, `search_vectors`, `search_keywords`, `traverse_graph`)에서 실행된 쿼리가 타입 접두사(`[SQL]`, `[Vector kNN]`, `[BM25 Keyword]`, `[Cypher]`)와 함께 캡처된다

**Evidence 및 이벤트 포함**:
- [ ] Stage 4 evidence에 `executed_queries` 리스트가 포함된다
- [ ] Done 이벤트에 Stage 4 쿼리 + Stage 6 Agent 쿼리가 병합되어 전달된다
- [ ] Agent 스킵 시에도 Stage 4 쿼리가 Done 이벤트에 포함된다

**Frontend 표시**:
- [ ] Queries 탭에서 SQL(blue), Cypher(purple), Vector kNN(teal), BM25(amber) 쿼리가 타입별 색상 뱃지로 구분된다
- [ ] 쿼리 타입별 건수 요약이 표시된다
- [ ] Pipeline Explorer의 SearchEvidence에 "Executed Queries" 섹션이 추가된다
- [ ] Pipeline Explorer의 AgentEvidence에서 쿼리 타입별 색상이 적용된다
