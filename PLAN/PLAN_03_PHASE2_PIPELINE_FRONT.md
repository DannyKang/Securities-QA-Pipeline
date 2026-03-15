# Implementation Plan - 03. Phase 2: 파이프라인 전반부 (Stage 0~5)

## 목표
질의가 들어오면 보안 검사 -> 용어 확장 -> 임베딩 -> 의도 분류 + 데이터소스 라우팅 -> 다중 소스 검색 -> 결과 통합까지 동작하는 것을 확인한다.

---

## Step 2-1: 데이터 모델 정의

### 작업
Pydantic v2 모델을 정의한다. 이후 모든 Stage가 이 모델을 공유한다.

### models/intent.py
```
RetrievalPlan (Enum):
  RDB_ONLY, RDB_FIRST, KEYWORD, VECTOR, GRAPH, HYBRID

Entity:
  name, type (product_name | company_name | indicator), value, confidence

Intent:
  type (str), confidence (float), original_query (str),
  domains (list[str]), entities (list[Entity]),
  complexity (simple | complex), is_cross_domain (bool),
  retrieval_plan (RetrievalPlan)
```

### models/search.py
```
ExpandedQuery:
  original, expanded, synonyms_applied, embedding_text, bm25_synonyms

RdbRecord:
  source_table (str), data (dict)

SearchHit:
  source (rdb | keyword | vector | graph),
  node_id (str?), score (float), content (str), metadata (dict)

SearchResult:
  rdb_records (list[RdbRecord]),
  keyword_hits (list[SearchHit]),
  vector_hits (list[SearchHit]),
  graph_hits (list[SearchHit]),
  retrieval_plan (RetrievalPlan)

FusedResult:
  ranked_items (list[SearchHit]),
  rdb_records (list[RdbRecord]),
  fusion_strategy (str),
  total_before_dedup (int)
```

### models/graph.py
```
SubgraphNode:
  node_id (str), labels (list[str]), properties (dict)

SubgraphEdge:
  edge_id (str), edge_type (str), source_id (str), target_id (str), properties (dict)

Subgraph:
  nodes (list[SubgraphNode]), edges (list[SubgraphEdge])
```

### models/response.py
```
StageEvent:
  stage (str), status (str), ms (int), detail (str?), evidence (dict?)

SourceReference:
  source_type (rdb | graph | vector), node_id (str?),
  table_name (str?), text (str), confidence (float?)

PipelineResult:
  answer (str), sources (list[SourceReference]),
  subgraph (Subgraph), stage_events (list[StageEvent]),
  executed_queries (list[str]),
  data_sources_used (list[str])
```

### models/validation.py
```
HallucinationResult:
  source_trust_score (float), claim_coverage (float),
  numeric_accuracy (float), final_score (float),
  confidence_label (high | medium | low), passed (bool)
```

### 산출물
- `backend/app/models/intent.py`
- `backend/app/models/search.py`
- `backend/app/models/graph.py`
- `backend/app/models/response.py`
- `backend/app/models/validation.py`

---

## Step 2-2: Stage 0 -- 보안 필터 (SecurityFilter)

### 작업
1. 입력 유효성 검사 (빈 입력, 길이 초과)
2. OpenCypher Injection 탐지
3. SQL Injection 탐지
4. Prompt Injection 탐지

### OpenCypher Injection 패턴 (Neptune 특화)
- 즉시 차단: `DETACH DELETE`, `CREATE`, `MERGE`, `SET`, `REMOVE` (쓰기 명령)
- 문맥 기반: `MATCH`, `RETURN`, `WHERE` 등이 단독으로는 차단하지 않되, 쓰기 키워드와 결합 시 차단

### SQL Injection 패턴
- `DROP TABLE`, `DELETE FROM`, `INSERT INTO`, `UPDATE ... SET`
- `UNION SELECT`, `; --`, `' OR 1=1`
- Prepared Statement를 사용하므로 2차 방어 역할

### Prompt Injection 패턴
- "이전 지시를 무시", "시스템 프롬프트를 출력", "너의 역할을 변경"
- DAN/Jailbreak 패턴

### evidence 출력
```python
evidence = {
    "input_query": query,
    "input_length": len(query),
    "checks": {
        "cypher_injection": {"passed": True, "detail": "..."},
        "sql_injection": {"passed": True, "detail": "..."},
        "prompt_injection": {"passed": True, "detail": "..."},
        "length_check": {"passed": True, "detail": "..."},
    },
    "result": "passed",  # or "blocked"
    "reason": None,       # 차단 사유
}
```

### 산출물
- `backend/app/pipeline/security_filter.py`

### 검증
- 정상 질의 10개 통과 확인
- OpenCypher/SQL/Prompt Injection 각 5개 차단 확인
- "이 펀드의 그래프를 보여줘" 같은 오탐 가능 문장 통과 확인

---

## Step 2-3: Stage 1 -- 용어 확장 (GlossaryExpander)

### 작업
1. `data/glossary.json` 작성 (ETF 도메인 약어 + 동의어)
2. 약어 치환 + 동의어 수집

### glossary.json 초기 데이터 (aos-neptune 도메인 기반)
```json
{
  "abbreviations": {
    "ETF": "상장지수펀드",
    "NAV": "순자산가치",
    "AUM": "운용자산규모",
    "TER": "총보수비율",
    "KSD": "한국예탁결제원",
    "iNAV": "추정순자산가치"
  },
  "synonyms": {
    "수수료": ["보수", "비용", "총보수", "총보수비율", "TER"],
    "수익률": ["성과", "리턴", "수익", "performance"],
    "기준가": ["NAV", "순자산가치"],
    "보유종목": ["포트폴리오", "구성종목", "holdings"],
    "벤치마크": ["추적지수", "기초지수", "benchmark"],
    "운용사": ["자산운용사", "운용회사"]
  }
}
```

### evidence 출력
```python
evidence = {
    "original_query": query,
    "expanded_query": expanded,
    "synonyms_applied": ["수수료 -> 보수, 비용"],
    "bm25_synonyms": ["보수", "비용"],
    "embedding_text": embedding_text,
}
```

### 산출물
- `backend/app/pipeline/glossary_expander.py`
- `backend/app/data/glossary.json`

### 검증
- "ETF 수수료 얼마?" -> expanded에 "상장지수펀드", bm25_synonyms에 "보수", "비용" 포함

---

## Step 2-4: Stage 3 -- 의도 분류 + 데이터소스 라우팅 (IntentClassifier)

### 작업
1. **2단계 분류 전략**: 키워드 매칭 (1단계) + LLM 폴백 (2단계)
2. 엔티티 추출 (상품명, 지표명) + LLM 추출 엔티티 병합
3. **의도 -> RetrievalPlan 매핑** (핵심 신규 로직)

### 2단계 분류 전략
```
1단계 - 키워드 매칭 (빠름, ~1ms):
  - 키워드 히트 수 기반 confidence 산출
  - confidence >= 0.5 → 이 결과 사용 (LLM 호출 안 함)

2단계 - LLM 폴백 (정확, ~1-2초):
  - 키워드 confidence < 0.5일 때만 호출
  - Bedrock LLM에 구조화된 JSON 응답 요청
  - 의도 유형, 신뢰도, 엔티티, 복잡도, 크로스도메인 여부 반환
  - LLM 호출 실패 시 키워드 결과로 안전하게 폴백
  - 모델: settings.intent_model_id (INTENT_LLM 환경변수, 미설정 시 RESPONSE_LLM)
```

### IntentClassifier 초기화
```python
class IntentClassifier:
    def __init__(self, bedrock_client=None, model_id: str = "") -> None:
        self._bedrock = bedrock_client  # LLM 폴백용
        self._model_id = model_id       # settings.intent_model_id

# PipelineOrchestrator에서:
self._intent_clf = IntentClassifier(
    bedrock_client=bedrock,
    model_id=settings.intent_model_id,
)
```

### 의도 유형 (ETF 도메인 중심으로 시작)
```
etf_fee         수수료/보수 조회
etf_performance 수익률 조회
etf_nav         기준가/NAV 조회
etf_overview    상품 개요
etf_holdings    보유종목 조회
etf_comparison  상품 비교
etf_risk        리스크 분석
etf_strategy    운용전략 분석
etf_distribution 배당/분배금 조회
etf_general     일반 질의 (폴백)
```

### 의도 -> RetrievalPlan 매핑
```
etf_fee          -> RDB_ONLY   (EtfProduct.total_expense_ratio)
etf_performance  -> RDB_ONLY   (EtfPerformance 테이블)
etf_nav          -> RDB_ONLY   (EtfDailyPrice 테이블)
etf_distribution -> RDB_ONLY   (EtfDistribution 테이블)
etf_holdings     -> RDB_FIRST  (EtfHolding + 필요 시 Graph 보강)
etf_overview     -> RDB_FIRST  (EtfProduct + 필요 시 문서 보강)
etf_comparison   -> HYBRID     (RDB 수치 비교 + 문서 분석)
etf_risk         -> HYBRID     (RDB 기본 + Graph/Vector 문서 분석)
etf_strategy     -> GRAPH      (투자설명서 Lexical Graph 탐색)
etf_general      -> HYBRID     (폴백: 모든 소스 검색)
```

### 엔티티 추출
- ETF 이름 패턴: "TIGER", "KODEX", "KBSTAR" 등 브랜드 + 키워드
- 한국어 조사 제거 (`의/를/을/이/가/은/는/에/에서/으로/로/와/과/도/만` 등)
- `original_query` 필드에 원본 질의를 보존 (에이전트 프롬프트 구성에 사용)
- LLM 폴백 시 LLM이 추출한 엔티티도 병합 (기존 엔티티와 중복 제거)

### evidence 출력
```python
evidence = {
    "intent_type": "etf_fee",
    "confidence": 0.85,
    "retrieval_plan": "RDB_ONLY",
    "complexity": "simple",
    "entities": [{"name": "TIGER 미국S&P500", "type": "product_name", "confidence": 0.9}],
    "matched_keywords": ["수수료"],
    "routing_reason": "수수료/보수 관련 키워드 감지 -> RDB_ONLY",
    "classification_method": "keyword_matching",  # 또는 "llm_fallback"
}
```

### 산출물
- `backend/app/pipeline/intent_classifier.py`

### 검증
- "TIGER 미국S&P500 수수료 얼마?" -> keyword_matching, intent: etf_fee, plan: RDB_ONLY
- "이 ETF의 운용전략은?" -> keyword_matching, intent: etf_strategy, plan: GRAPH
- "TIGER 차이나 vs KODEX 차이나 비교" -> keyword_matching, intent: etf_comparison, plan: HYBRID
- "이 상품에 장기 투자해도 안전한가요?" -> llm_fallback, intent: etf_risk, plan: HYBRID

---

## Step 2-5: Stage 4 -- 다중 소스 검색 (MultiSearcher)

### 작업
RetrievalPlan에 따라 필요한 소스만 조회한다.

### 소스별 검색 로직

#### RDB 검색
```python
def search_rdb(entities: list[Entity], intent: Intent) -> list[RdbRecord]:
    # 1. 엔티티에서 ksd_fund_code 또는 name_ko 추출
    # 2. 의도에 따라 필요한 테이블 조회
    #    - etf_fee: EtfProduct (total_expense_ratio 등)
    #    - etf_performance: EtfPerformance
    #    - etf_holdings: EtfHolding
    #    - etf_nav: EtfDailyPrice
    #    - etf_distribution: EtfDistribution
    # 3. 결과를 RdbRecord 리스트로 반환
```

#### Keyword 검색 (OpenSearch BM25)
```python
def search_keyword(query: str, expanded: ExpandedQuery) -> list[SearchHit]:
    # chunk 인덱스에서 BM25 검색
    # 한국어 불용어 필터링
```

#### Vector 검색 (OpenSearch kNN)
```python
def search_vector(vector: list[float]) -> list[SearchHit]:
    # chunk 인덱스에서 kNN 검색 (1024차원)
```

#### Graph 검색 (Neptune OpenCypher)
```python
def search_graph(entities: list[Entity]) -> list[SearchHit]:
    # 엔티티 이름으로 Neptune에서 노드 검색
    # 연결된 1-hop 이웃 탐색
    # Lexical Graph 구조 활용: Entity -> Chunk -> Source
```

### 산출물
- `backend/app/pipeline/multi_searcher.py`

### 검증
- RDB_ONLY: RDB만 호출되고 OpenSearch/Neptune 호출 안됨 확인
- HYBRID: 모든 소스가 호출됨 확인
- 각 소스별 결과가 source 필드로 구분됨 확인

---

## Step 2-6: Stage 5 -- 결과 통합 + 재순위화 (ResultFusioner)

### 작업
1. RDB 데이터 우선 배치
2. Keyword + Vector 결과 RRF 합산
3. 중복 제거 (같은 chunk_id)
4. 상위 K개 선정

### RDB 우선 처리 로직
```python
def fuse(search_result: SearchResult) -> FusedResult:
    # 1. RDB 레코드는 무조건 최우선 포함
    # 2. keyword_hits + vector_hits -> RRF fusion
    # 3. graph_hits는 별도 구조 정보로 보존
    # 4. RDB 값과 다른 소스 값 충돌 체크
    #    - 같은 필드(수수료율 등)에 다른 값 -> RDB 값 채택, 충돌 기록
    # 5. 중복 chunk_id 제거
    # 6. 상위 K개 결과 반환
```

### 산출물
- `backend/app/pipeline/result_fusioner.py`

### 검증
- RDB 레코드가 항상 결과 최상위에 위치
- RRF 합산 결과의 순서가 합리적
- 중복 chunk가 제거됨

---

## Phase 2 완료 기준

- [x] 보안 필터가 Injection을 차단하고 정상 질의를 통과시킨다
- [x] 용어 확장이 ETF 도메인 약어/동의어를 처리한다
- [x] 의도 분류가 10가지 의도를 구분하고 RetrievalPlan을 결정한다
- [x] "수수료 얼마?" -> RDB_ONLY로 RDB만 조회한다
- [x] "운용전략 분석" -> GRAPH로 Neptune을 탐색한다
- [x] 결과 통합에서 RDB 데이터가 항상 우선한다
- [x] 각 Stage별 StageEvent가 evidence dict와 함께 생성된다
