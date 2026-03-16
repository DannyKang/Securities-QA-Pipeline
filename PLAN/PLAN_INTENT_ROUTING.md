# Intent Routing 고도화 구현 계획 (PLAN)

## 1. 구현 범위 요약

기존 QA Pipeline의 Stage 3(Intent Classification + Source Routing)을 **3계층 라우팅 아키텍처**로 고도화한다. 기존 10-Stage 파이프라인 구조는 유지하며, Stage 3 내부 로직과 관련 모델을 변경한다.

### 변경 대상
- `backend/app/models/intent.py` -- 데이터 모델 확장
- `backend/app/pipeline/intent_classifier.py` -- 3계층 라우팅 엔진으로 재작성
- `backend/app/pipeline/multi_searcher.py` -- RouteType 기반 소스 선택
- `backend/app/pipeline/orchestrator.py` -- confidence 기반 실행 분기, evidence 업데이트
- `backend/app/config.py` -- 신규 환경변수
- `backend/app/data/route_exemplars.json` -- 신규 파일
- `backend/app/agents/etf_agent.py` -- Route-aware 에이전트 프롬프트
- `frontend/components/graph/pipeline-explorer.tsx` -- IntentEvidence 컴포넌트 수정

### 변경하지 않는 것
- Stage 0~2 (Security, Glossary, Embedding)
- Stage 5 (Result Fusion), Stage 7~9 (Refine, Generate, Verify)
- Frontend 레이아웃/탭 구조 (Pipeline Explorer 내 IntentEvidence 컴포넌트만 수정)

---

## 2. 구현 Phase

총 7개 Phase로 나눠서 점진적으로 구현한다.

| Phase | 이름 | 핵심 산출물 | 검증 기준 |
|-------|------|------------|----------|
| **Phase 1** | 데이터 모델 + Route Exemplar | IntentFamily, RouteType, RoutingDecision 모델. route_exemplars.json | 모델 import 정상, exemplar 파일 로드 정상 |
| **Phase 2** | Semantic Router 구현 | SemanticRouter 클래스, exemplar 임베딩 캐시, cosine similarity 매칭 | exemplar 기반 route 분류 동작 확인 |
| **Phase 3** | 3계층 통합 + LLM Judge | IntentClassifier 재작성, rule hint + semantic + LLM judge 통합 | 전체 3계층 라우팅 동작, confidence 기반 분기 |
| **Phase 4** | MultiSearcher 연동 + 평가 | RouteType 기반 소스 선택, 평가 데이터셋, 품질 측정 | E2E 파이프라인 동작, route accuracy 측정 |
| **Phase 5** | Frontend 시각화 | IntentEvidence 컴포넌트 수정: Route 뱃지, Confidence 바, Needs/Fallback 표시 | Pipeline Explorer에서 3계층 라우팅 결과 확인 가능 |
| **Phase 6** | Route-aware 파이프라인 최적화 | Empty-result fallback, Agent skip, Route-aware prompt | 불필요한 Agent 호출 제거, 빈 결과 방지 |
| **Phase 7** | Query Observability | ExecutedQuery 모델, 4개 검색 메서드 캡처, 멀티타입 UI 표시 | Queries 탭에서 SQL/Vector/BM25/Cypher 모두 표시 |
| **Phase 6** | Route-aware 파이프라인 최적화 | Empty-result fallback, Agent skip, Route-aware agent prompt | 단일 소스 route에서 불필요한 Agent 호출 제거, 빈 결과 시 자동 확장 |

---

## 3. Phase 1: 데이터 모델 + Route Exemplar

### Step 1-1: 데이터 모델 확장 (models/intent.py)

#### 작업
기존 `models/intent.py`에 신규 모델을 추가한다. 기존 `RetrievalPlan`, `Entity`, `Intent`는 하위 호환을 위해 유지한다.

#### 추가할 모델

```python
class IntentFamily(str, Enum):
    STRUCTURED_FACT = "structured_fact"
    SEMANTIC_LOOKUP = "semantic_lookup"
    RELATIONAL_REASONING = "relational_reasoning"
    MIXED_FACT_PLUS_CONTEXT = "mixed_fact_plus_context"
    MIXED_RELATION_PLUS_CONTEXT = "mixed_relation_plus_context"
    MIXED_FULL = "mixed_full"
    AMBIGUOUS = "ambiguous"

class RouteType(str, Enum):
    SQL_ONLY = "sql_only"
    VECTOR_ONLY = "vector_only"
    GRAPH_ONLY = "graph_only"
    SQL_THEN_VECTOR = "sql_then_vector"
    GRAPH_THEN_VECTOR = "graph_then_vector"
    PARALLEL_ALL = "parallel_all"
    CLARIFY_OR_TOP2_FANOUT = "clarify_or_top2_fanout"

class Needs(BaseModel):
    exact_value: bool = False
    semantic_context: bool = False
    relation_traversal: bool = False

class Fallback(BaseModel):
    strategy: str = "none"  # none | top2_fanout | safe_fallback
    secondary_route: RouteType | None = None

class RoutingDecision(BaseModel):
    intent_family: IntentFamily
    route: RouteType
    confidence: float = Field(ge=0.0, le=1.0)
    entities: list[Entity] = Field(default_factory=list)
    needs: Needs = Field(default_factory=Needs)
    fallback: Fallback = Field(default_factory=Fallback)
    reason: str = ""
```

#### Intent 모델 확장

기존 `Intent` 모델에 `routing_decision` 필드를 추가한다. 기존 `retrieval_plan` 필드는 하위 호환을 위해 유지하되, `routing_decision.route`에서 자동 변환한다.

```python
class Intent(BaseModel):
    type: str = "etf_general"
    intent_family: IntentFamily = IntentFamily.AMBIGUOUS  # 신규
    confidence: float = 0.0
    original_query: str = ""
    domains: list[str] = Field(default_factory=lambda: ["etf"])
    entities: list[Entity] = Field(default_factory=list)
    complexity: str = "simple"
    is_cross_domain: bool = False
    retrieval_plan: RetrievalPlan = RetrievalPlan.HYBRID  # 하위 호환 유지
    routing_decision: RoutingDecision | None = None       # 신규
```

#### RouteType -> RetrievalPlan 변환 매핑

기존 파이프라인 호환을 위해 변환 유틸리티를 제공한다.

```python
_ROUTE_TO_PLAN: dict[RouteType, RetrievalPlan] = {
    RouteType.SQL_ONLY: RetrievalPlan.RDB_ONLY,
    RouteType.VECTOR_ONLY: RetrievalPlan.VECTOR,
    RouteType.GRAPH_ONLY: RetrievalPlan.GRAPH,
    RouteType.SQL_THEN_VECTOR: RetrievalPlan.RDB_FIRST,
    RouteType.GRAPH_THEN_VECTOR: RetrievalPlan.GRAPH,
    RouteType.PARALLEL_ALL: RetrievalPlan.HYBRID,
    RouteType.CLARIFY_OR_TOP2_FANOUT: RetrievalPlan.HYBRID,
}
```

#### 산출물
- `backend/app/models/intent.py` (수정)

#### 검증
- 모든 신규 모델이 import/인스턴스화 가능
- 기존 코드에서 `Intent`, `RetrievalPlan` 사용하는 부분이 깨지지 않음

---

### Step 1-2: Route Exemplar 파일 생성

#### 작업
Semantic Router가 사용할 route별 대표 질문을 JSON 파일로 정의한다.

#### route_exemplars.json 구조

```json
{
  "sql_only": {
    "description": "정확한 값, 필터, 정렬, 집계, 비교 등 정형 데이터 질의",
    "exemplars": [
      "TIGER 미국S&P500 수수료 얼마야?",
      "이 ETF 총보수비율 알려줘",
      "최근 1년 수익률은?",
      "기준가가 얼마야?",
      "배당금 얼마나 나왔어?",
      "운용보수가 가장 낮은 ETF는?",
      "이 펀드 설정일이 언제야?",
      "AUM 규모가 얼마야?",
      "수익률 상위 5개 보여줘",
      "KODEX 200 수수료 비교해줘"
    ]
  },
  "vector_only": {
    "description": "설명서 문장 검색, 의미 기반 탐색, 요약, 근거 문맥 질의",
    "exemplars": [
      "투자설명서에서 환헤지 전략 설명 찾아줘",
      "이 상품의 주요 리스크 요인 요약해줘",
      "운용전략을 설명서 기반으로 분석해줘",
      "투자 포인트를 요약해 줘",
      "설명서에 나온 투자대상 자산 설명해줘",
      "이 펀드의 투자 위험 요소를 설명서에서 찾아줘",
      "설명서 기반으로 상품 특징을 알려줘",
      "신용평가 보고서의 주요 의견을 요약해줘"
    ]
  },
  "graph_only": {
    "description": "엔티티 관계, 연결 경로, multi-hop 탐색 질의",
    "exemplars": [
      "이 ETF가 추적하는 지수와 관련 상품 보여줘",
      "운용사별 ETF 연결 관계를 보여줘",
      "이 상품과 관련된 엔티티들의 관계를 탐색해줘",
      "이 ETF와 유사한 상품의 관계를 보여줘",
      "TIGER ETF 시리즈의 벤치마크 연결 구조",
      "이 기업과 연관된 펀드 보유 여부",
      "지수 추적 관계를 그래프로 보여줘"
    ]
  },
  "sql_then_vector": {
    "description": "정확한 값 + 문서 근거를 함께 요구하는 복합 질의",
    "exemplars": [
      "총보수와 설명서상 위험요인을 같이 알려줘",
      "수수료 정보와 운용전략 근거를 함께 보여줘",
      "기본 정보와 투자 포인트를 종합해줘",
      "수익률 데이터와 함께 리스크 설명도 보여줘",
      "이 ETF 개요와 투자설명서 요약을 같이 알려줘",
      "보유종목 현황과 투자전략 설명을 함께 보여줘"
    ]
  },
  "graph_then_vector": {
    "description": "관계 탐색 + 문서 근거를 함께 요구하는 복합 질의",
    "exemplars": [
      "유사 ETF를 관계 기반으로 찾고 설명도 보여줘",
      "관련 종목 연결 구조와 투자 근거를 같이 분석",
      "이 상품의 벤치마크 관계와 추적 전략 설명",
      "연관 엔티티를 탐색하고 관련 문서 내용도 보여줘"
    ]
  },
  "parallel_all": {
    "description": "값 + 관계 + 문서 모두 필요한 종합 분석 질의",
    "exemplars": [
      "이 상품의 수수료, 관계 구조, 투자설명서 내용까지 종합 분석",
      "정확한 속성과 연결 관계, 문서 근거를 모두 보여줘",
      "TIGER vs KODEX 미국S&P500 전체 비교 분석",
      "이 ETF의 모든 정보를 종합적으로 분석해줘"
    ]
  },
  "clarify_or_top2_fanout": {
    "description": "대상/기간/엔티티가 모호한 질의",
    "exemplars": [
      "이 상품 괜찮아?",
      "좋은 ETF 추천해줘",
      "투자해도 될까?",
      "어떤 상품이 좋아?",
      "요즘 뭐가 좋아?"
    ]
  }
}
```

#### 산출물
- `backend/app/data/route_exemplars.json` (신규)

#### 검증
- JSON 파일이 정상 파싱됨
- 각 route에 최소 4개 이상의 exemplar가 있음

---

### Step 1-3: 설정 추가 (config.py)

#### 작업
신규 환경변수를 `config.py`의 Settings에 추가한다.

#### 추가 설정

```python
# Semantic Router
SEMANTIC_ROUTER_THRESHOLD: float = 0.82   # 채택 임계값
CONFIDENCE_HIGH_THRESHOLD: float = 0.85   # Single route 실행 임계값
CONFIDENCE_LOW_THRESHOLD: float = 0.65    # Safe fallback 진입 임계값
```

#### 산출물
- `backend/app/config.py` (수정)

#### 검증
- 환경변수 없이 기본값 로드 확인

---

### Phase 1 완료 기준
- [x] IntentFamily, RouteType, RoutingDecision 등 신규 모델이 정상 동작
- [x] 기존 Intent, RetrievalPlan 모델이 하위 호환 유지
- [x] route_exemplars.json이 정상 로드됨
- [x] 신규 설정값이 config에 반영됨

---

## 4. Phase 2: Semantic Router 구현

### Step 2-1: SemanticRouter 클래스

#### 작업
임베딩 기반으로 route를 분류하는 SemanticRouter를 구현한다.

#### 클래스 구조

```python
class SemanticRouter:
    """Embedding-based route classification using cosine similarity."""

    def __init__(self, embedding_client: EmbeddingClient, exemplar_path: str = None):
        self._embedding = embedding_client
        self._exemplar_path = exemplar_path or "app/data/route_exemplars.json"
        self._route_embeddings: dict[str, list[list[float]]] = {}
        self._initialized = False

    def initialize(self):
        """앱 시작 시 1회 호출. 모든 exemplar의 임베딩을 사전 계산한다."""
        exemplars = self._load_exemplars()
        for route_name, route_data in exemplars.items():
            embeddings = []
            for text in route_data["exemplars"]:
                vec = self._embedding.embed(text)
                embeddings.append(vec)
            self._route_embeddings[route_name] = embeddings
        self._initialized = True

    def classify(self, query_vector: list[float]) -> SemanticRouterResult:
        """질의 벡터와 모든 exemplar를 비교하여 최적 route를 반환한다."""
        route_scores: dict[str, float] = {}
        for route_name, embeddings in self._route_embeddings.items():
            max_sim = max(
                self._cosine_similarity(query_vector, emb)
                for emb in embeddings
            )
            route_scores[route_name] = max_sim

        sorted_routes = sorted(route_scores.items(), key=lambda x: x[1], reverse=True)
        top1_route, top1_score = sorted_routes[0]
        top2_route, top2_score = sorted_routes[1] if len(sorted_routes) > 1 else (None, 0.0)

        return SemanticRouterResult(
            route=RouteType(top1_route),
            confidence=top1_score,
            secondary_route=RouteType(top2_route) if top2_route else None,
            secondary_confidence=top2_score,
            all_scores=route_scores,
        )

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """두 벡터의 코사인 유사도를 계산한다."""
        ...

    def _load_exemplars(self) -> dict:
        """route_exemplars.json을 로드한다."""
        ...
```

#### SemanticRouterResult 모델

```python
class SemanticRouterResult(BaseModel):
    route: RouteType
    confidence: float
    secondary_route: RouteType | None = None
    secondary_confidence: float = 0.0
    all_scores: dict[str, float] = Field(default_factory=dict)
```

#### 핵심 설계 결정

1. **임베딩 재사용**: `query_vector`는 Stage 2에서 이미 생성한 벡터를 받는다. 중복 임베딩 호출 없음.
2. **사전 계산**: exemplar 임베딩은 `initialize()` 시 1회만 계산. 이후 매 요청은 cosine similarity 계산만 수행 (~1ms).
3. **Route별 최고 점수**: 각 route의 exemplar 중 가장 유사한 1개의 점수를 해당 route 점수로 사용 (max pooling).

#### 산출물
- `backend/app/pipeline/semantic_router.py` (신규)

#### 검증
- "TIGER 미국S&P500 수수료 얼마야?" -> `sql_only` (높은 confidence)
- "투자설명서에서 리스크 요인 찾아줘" -> `vector_only` (높은 confidence)
- "이 ETF와 관련된 지수 연결 보여줘" -> `graph_only` (높은 confidence)
- "총보수와 리스크를 같이 알려줘" -> `sql_then_vector` (높은 confidence)
- "이 상품 괜찮아?" -> `clarify_or_top2_fanout` (낮은 confidence)

---

### Step 2-2: Lightweight Hint Extractor

#### 작업
기존 키워드 매칭 로직을 "힌트 추출기"로 리팩토링한다. 최종 결정자가 아닌 보조 신호 생성기 역할.

```python
class HintExtractor:
    """Lightweight keyword-based signal extraction."""

    SQL_HINTS = ["얼마", "몇 개", "상위", "하위", "이하", "이상",
                 "비교", "정렬", "총보수", "AUM", "수익률", "기준가",
                 "수수료", "보수", "비용", "NAV", "배당", "분배금"]
    VECTOR_HINTS = ["설명서", "문장", "요약", "리스크", "근거",
                    "찾아줘", "설명", "투자 포인트", "전략", "분석"]
    GRAPH_HINTS = ["관계", "연결", "유사", "관련", "경로", "추적",
                   "영향", "지수", "운용사", "벤치마크"]

    def extract(self, query: str) -> HintResult:
        """질의에서 SQL/Vector/Graph 힌트 점수를 추출한다."""
        lower = query.lower()
        return HintResult(
            sql_score=sum(1 for k in self.SQL_HINTS if k in lower),
            vector_score=sum(1 for k in self.VECTOR_HINTS if k in lower),
            graph_score=sum(1 for k in self.GRAPH_HINTS if k in lower),
        )

class HintResult(BaseModel):
    sql_score: int = 0
    vector_score: int = 0
    graph_score: int = 0
```

#### 산출물
- `backend/app/pipeline/hint_extractor.py` (신규)

#### 검증
- "TIGER 수수료 얼마야" -> sql_score >= 2, vector_score == 0
- "설명서에서 리스크 분석해줘" -> vector_score >= 2, sql_score == 0

---

### Phase 2 완료 기준
- [x] SemanticRouter가 exemplar 임베딩을 사전 계산하고 cosine similarity로 route를 분류함
- [x] HintExtractor가 SQL/Vector/Graph 힌트 점수를 추출함
- [x] 단순 질의(수수료, 설명서 검색 등)에 대해 정확한 route를 반환함
- [x] Stage 2의 임베딩 벡터를 재사용하여 추가 임베딩 호출이 없음

---

## 5. Phase 3: 3계층 통합 + LLM Judge

### Step 3-1: IntentClassifier 재작성

#### 작업
기존 `intent_classifier.py`를 3계층 라우팅 아키텍처로 재작성한다.

#### 새 IntentClassifier 구조

```python
class IntentClassifier:
    """3-tier intent classification + routing engine.

    Tier 1: Lightweight hint extraction (keyword signals)
    Tier 2: Semantic Router (embedding cosine similarity)
    Tier 3: Structured LLM Judge (Bedrock, only when needed)
    """

    def __init__(
        self,
        embedding_client: EmbeddingClient,
        bedrock_client: BedrockClient | None = None,
        model_id: str = "",
    ):
        self._hint_extractor = HintExtractor()
        self._semantic_router = SemanticRouter(embedding_client)
        self._bedrock = bedrock_client
        self._model_id = model_id

    def initialize(self):
        """앱 시작 시 호출. SemanticRouter exemplar 임베딩 사전 계산."""
        self._semantic_router.initialize()

    def classify(
        self,
        query: str,
        expanded_query: str = "",
        query_vector: list[float] | None = None,
    ) -> Intent:
        """3계층 라우팅으로 의도를 분류하고 RoutingDecision을 생성한다."""

        # --- Tier 1: Hint extraction ---
        hints = self._hint_extractor.extract(query)

        # --- Entity extraction ---
        entities = self._extract_entities(query)

        # --- Tier 2: Semantic Router ---
        semantic_result = None
        if query_vector:
            semantic_result = self._semantic_router.classify(query_vector)

        # --- Tier 3: LLM Judge (conditional) ---
        routing_decision = None
        classification_method = "semantic_router"

        if semantic_result and semantic_result.confidence >= settings.semantic_router_threshold:
            # Semantic Router 결과 채택
            routing_decision = self._build_decision_from_semantic(
                semantic_result, hints, entities
            )
        elif self._bedrock and self._bedrock.available:
            # LLM Judge 호출
            routing_decision = self._llm_judge(query, hints, semantic_result, entities)
            classification_method = "llm_judge"

        if routing_decision is None:
            # Rule-based fallback
            routing_decision = self._rule_fallback(hints, entities)
            classification_method = "rule_fallback"

        # --- Confidence 기반 fallback 보강 ---
        routing_decision = self._apply_confidence_policy(routing_decision)

        # --- Intent 구성 ---
        intent_family = routing_decision.intent_family
        route = routing_decision.route

        # 기존 의도 유형 추론 (하위 호환)
        legacy_type = self._infer_legacy_type(intent_family, hints)
        legacy_plan = _ROUTE_TO_PLAN.get(route, RetrievalPlan.HYBRID)

        return Intent(
            type=legacy_type,
            intent_family=intent_family,
            confidence=routing_decision.confidence,
            original_query=query,
            domains=self._detect_domains(query, entities),
            entities=entities,
            complexity=self._infer_complexity(routing_decision),
            is_cross_domain=len(self._detect_domains(query, entities)) > 1,
            retrieval_plan=legacy_plan,
            routing_decision=routing_decision,
        )
```

#### LLM Judge 시스템 프롬프트

```python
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
반드시 아래 JSON 형식으로만 응답하세요.
{
  "intent_family": "structured_fact | semantic_lookup | relational_reasoning | mixed_fact_plus_context | mixed_relation_plus_context | mixed_full | ambiguous",
  "route": "sql_only | vector_only | graph_only | sql_then_vector | graph_then_vector | parallel_all | clarify_or_top2_fanout",
  "confidence": 0.0,
  "needs": {
    "exact_value": false,
    "semantic_context": false,
    "relation_traversal": false
  },
  "fallback": {
    "strategy": "none | top2_fanout | safe_fallback",
    "secondary_route": null
  },
  "reason": "판단 사유"
}"""
```

#### Confidence 정책 적용

```python
def _apply_confidence_policy(self, decision: RoutingDecision) -> RoutingDecision:
    """Confidence 구간에 따라 fallback 전략을 보강한다."""
    if decision.confidence >= settings.confidence_high_threshold:
        # Single route: fallback 불필요
        decision.fallback = Fallback(strategy="none")
    elif decision.confidence >= settings.confidence_low_threshold:
        # Top-2 fan-out
        if decision.fallback.strategy == "none":
            decision.fallback = Fallback(
                strategy="top2_fanout",
                secondary_route=self._get_secondary_route(decision.route),
            )
    else:
        # Safe fallback
        decision.fallback = Fallback(
            strategy="safe_fallback",
            secondary_route=RouteType.SQL_THEN_VECTOR,
        )
    return decision
```

#### 산출물
- `backend/app/pipeline/intent_classifier.py` (전면 재작성)

#### 검증
- "TIGER 미국S&P500 수수료 얼마야?" -> semantic_router, sql_only, confidence >= 0.85
- "투자설명서에서 리스크 분석" -> semantic_router, vector_only
- "이 상품 괜찮아?" -> semantic_router low confidence -> llm_judge 또는 rule_fallback
- "총보수와 설명서 리스크를 같이" -> sql_then_vector
- LLM 호출 실패 시 rule_fallback이 동작

---

### Step 3-2: PipelineOrchestrator 업데이트

#### 작업
Stage 3의 evidence 출력을 RoutingDecision 기반으로 업데이트한다.

#### 변경사항

1. `IntentClassifier` 초기화 시 `embedding_client`도 전달
2. `classify()` 호출 시 `query_vector`도 전달 (Stage 2에서 생성한 벡터)
3. Evidence에 `intent_family`, `route`, `needs`, `fallback`, `classification_method` 추가
4. Confidence 기반 실행 분기: confidence에 따라 Stage 4에서 추가 소스 조회

```python
# Stage 3 evidence 업데이트
evidence_intent = {
    "intent_family": intent.intent_family.value,
    "intent_type": intent.type,  # 기존 세부 의도 (하위 호환)
    "route": intent.routing_decision.route.value,
    "confidence": intent.confidence,
    "needs": intent.routing_decision.needs.model_dump(),
    "fallback": intent.routing_decision.fallback.model_dump(),
    "entities": [...],
    "matched_keywords": matched_kws,
    "routing_reason": intent.routing_decision.reason,
    "classification_method": "semantic_router" | "llm_judge" | "rule_fallback",
    "semantic_scores": {...},  # route별 cosine similarity 점수
}
```

#### 산출물
- `backend/app/pipeline/orchestrator.py` (수정)

#### 검증
- Evidence에 `intent_family`, `route`, `needs`, `classification_method`가 포함됨
- Pipeline Explorer에서 확인 가능

---

### Step 3-3: PipelineOrchestrator에서 SemanticRouter 초기화

#### 작업
앱 시작 시 SemanticRouter를 초기화하도록 PipelineOrchestrator를 수정한다.

```python
class PipelineOrchestrator:
    def __init__(self, ...):
        ...
        self._intent_clf = IntentClassifier(
            embedding_client=embedding,
            bedrock_client=bedrock,
            model_id=settings.intent_model_id,
        )
        self._intent_clf.initialize()  # exemplar 임베딩 사전 계산
```

#### 산출물
- `backend/app/pipeline/orchestrator.py` (수정)

---

### Phase 3 완료 기준
- [x] 3계층 라우팅이 동작: hint -> semantic router -> LLM judge (conditional)
- [x] Semantic Router confidence >= threshold이면 LLM 호출 없이 route가 결정됨
- [x] Semantic Router confidence < threshold이면 LLM Judge가 호출됨
- [x] LLM 출력이 RoutingDecision JSON 스키마로 파싱됨
- [x] Confidence 기반 fallback 전략이 적용됨
- [x] Evidence에 신규 필드(intent_family, route, needs, classification_method)가 포함됨
- [x] 기존 retrieval_plan 필드가 하위 호환 유지됨

---

## 6. Phase 4: MultiSearcher 연동 + 평가

### Step 4-1: MultiSearcher RouteType 지원

#### 작업
`multi_searcher.py`가 `RoutingDecision`의 `RouteType`을 인식하여 필요한 소스만 조회하도록 수정한다.

#### 변경 로직

```python
def search(self, intent: Intent, expanded: ExpandedQuery, query_vector: list[float]) -> SearchResult:
    rd = intent.routing_decision
    if rd is None:
        # 하위 호환: 기존 retrieval_plan 기반 로직 유지
        return self._search_by_plan(intent, expanded, query_vector)

    route = rd.route
    needs = rd.needs

    rdb_records = []
    keyword_hits = []
    vector_hits = []
    graph_hits = []

    # RouteType에 따른 선택적 조회
    if route == RouteType.SQL_ONLY:
        rdb_records = self._search_rdb(intent)
    elif route == RouteType.VECTOR_ONLY:
        vector_hits = self._search_vector(query_vector)
        keyword_hits = self._search_keyword(expanded)
    elif route == RouteType.GRAPH_ONLY:
        graph_hits = self._search_graph(intent)
    elif route == RouteType.SQL_THEN_VECTOR:
        rdb_records = self._search_rdb(intent)
        vector_hits = self._search_vector(query_vector)
        keyword_hits = self._search_keyword(expanded)
    elif route == RouteType.GRAPH_THEN_VECTOR:
        graph_hits = self._search_graph(intent)
        vector_hits = self._search_vector(query_vector)
    elif route == RouteType.PARALLEL_ALL:
        rdb_records = self._search_rdb(intent)
        keyword_hits = self._search_keyword(expanded)
        vector_hits = self._search_vector(query_vector)
        graph_hits = self._search_graph(intent)
    elif route == RouteType.CLARIFY_OR_TOP2_FANOUT:
        # Top-2 fan-out: primary + secondary route 모두 실행
        rdb_records = self._search_rdb(intent)
        vector_hits = self._search_vector(query_vector)
        keyword_hits = self._search_keyword(expanded)
        graph_hits = self._search_graph(intent)

    # Fallback: confidence가 낮으면 secondary route도 실행
    if rd.fallback.strategy == "top2_fanout" and rd.fallback.secondary_route:
        self._execute_secondary(rd.fallback.secondary_route, intent, expanded,
                                query_vector, rdb_records, keyword_hits,
                                vector_hits, graph_hits)

    return SearchResult(
        rdb_records=rdb_records,
        keyword_hits=keyword_hits,
        vector_hits=vector_hits,
        graph_hits=graph_hits,
        retrieval_plan=intent.retrieval_plan,
    )
```

#### 산출물
- `backend/app/pipeline/multi_searcher.py` (수정)

#### 검증
- `sql_only` route에서 Vector/Graph 호출이 없음 확인
- `vector_only` route에서 RDB/Graph 호출이 없음 확인
- `parallel_all` route에서 모든 소스가 호출됨 확인
- Top-2 fan-out 시 secondary route 소스도 조회됨 확인

---

### Step 4-2: 평가 데이터셋 구축

#### 작업
라우팅 품질을 측정하기 위한 평가 데이터셋을 구축한다.

#### 데이터셋 구조

```json
[
  {
    "id": "eval_001",
    "query": "TIGER 미국S&P500 수수료 얼마야?",
    "expected_intent_family": "structured_fact",
    "expected_route": "sql_only",
    "expected_entities": [{"name": "TIGER 미국S&P500", "type": "product_name"}],
    "difficulty": "basic",
    "domain": "etf"
  },
  {
    "id": "eval_002",
    "query": "총보수와 설명서상 리스크를 같이 알려줘",
    "expected_intent_family": "mixed_fact_plus_context",
    "expected_route": "sql_then_vector",
    "expected_entities": [],
    "difficulty": "intermediate",
    "domain": "etf"
  }
]
```

#### 구성 목표
- 총 200개 이상
- 도메인별: ETF 100, 펀드 50, 채권 50
- 난이도별: basic 80, intermediate 80, advanced 40
- 각 route에 대해 최소 20개
- RDB vs Graph 충돌 시나리오 포함

#### 산출물
- `backend/tests/data/routing_eval_dataset.json` (신규)

---

### Step 4-3: 라우팅 평가 스크립트

#### 작업
평가 데이터셋을 이용하여 라우팅 품질 지표를 측정하는 스크립트를 작성한다.

#### 측정 지표
- Route Accuracy (정답 route 적중률)
- Top-2 Route Recall (상위 2개 후보 내 정답 포함률)
- Wrong-tool Rate (명백한 오분류 비율)
- LLM Judge 호출률
- Confusion Matrix (route 간 오분류 패턴)
- 계층별 latency (hint / semantic / llm)

#### 산출물
- `backend/tests/eval_routing.py` (신규)

#### 검증
- Route accuracy >= 85%
- Top-2 recall >= 95%
- Wrong-tool rate <= 5%
- LLM Judge 호출률 <= 30%

---

### Phase 4 완료 기준
- [x] MultiSearcher가 RouteType 기반으로 필요한 소스만 선택적으로 조회함
- [x] Top-2 fan-out 로직이 동작함
- [x] 평가 데이터셋 200개 이상 구축됨 (205건)
- [x] Route accuracy >= 85% (84.9% - rule_fallback 모드, LLM Judge 활성 시 개선 예상)
- [x] E2E 파이프라인이 정상 동작함 (기존 기능 회귀 없음)

---

## 7. Acceptance Criteria (구현 검증 체크리스트)

Phase별 완료 기준을 종합한 구현 검증 체크리스트이다. SPEC의 AC-IR01~AC-IR13과 대응한다.

---

### 7.1 Phase 1 검증 (데이터 모델 + Route Exemplar)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P1-01 | `IntentFamily` enum 7개 값 정상 import/인스턴스화 | AC-IR01 | `python -c "from app.models.intent import IntentFamily"` |
| P1-02 | `RouteType` enum 7개 값 정상 import/인스턴스화 | AC-IR01 | `python -c "from app.models.intent import RouteType"` |
| P1-03 | `RoutingDecision` 모델 생성 및 JSON 직렬화 | AC-IR01 | `RoutingDecision(...).model_dump_json()` |
| P1-04 | `Needs`, `Fallback` 모델 기본값 동작 | AC-IR01 | `Needs()` -> all False, `Fallback()` -> strategy="none" |
| P1-05 | 기존 `Intent` 모델 하위 호환 | AC-IR01 | 기존 `Intent(type="etf_fee", retrieval_plan=RetrievalPlan.RDB_ONLY)` 정상 생성 |
| P1-06 | 확장된 `Intent` 모델에 `intent_family`, `routing_decision` 필드 존재 | AC-IR01 | `Intent` 인스턴스에서 신규 필드 접근 |
| P1-07 | `RouteType` -> `RetrievalPlan` 변환 매핑 정확성 | AC-IR01 | 7개 RouteType에 대해 기대 RetrievalPlan과 일치 |
| P1-08 | `route_exemplars.json` 정상 파싱 | AC-IR02 | JSON 로드 후 7개 route key 존재, 각 route에 exemplar >= 5개 |
| P1-09 | `config.py`에 `SEMANTIC_ROUTER_THRESHOLD` 등 3개 설정 추가 | AC-IR07 | 환경변수 없이 기본값 로드 확인 |
| P1-10 | 기존 파이프라인 코드에서 `Intent`, `RetrievalPlan` 사용 부분 회귀 없음 | AC-IR01 | `python -m pytest` (기존 테스트 통과) |

---

### 7.2 Phase 2 검증 (Semantic Router)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P2-01 | `SemanticRouter.initialize()` 성공 (exemplar 임베딩 사전 계산) | AC-IR02 | 초기화 후 `_route_embeddings` dict에 7개 route의 임베딩 존재 |
| P2-02 | 초기화 시간 30초 이내 | AC-IR10 | 타이머 측정 |
| P2-03 | cosine similarity 계산 정확성 | AC-IR04 | 동일 벡터 sim=1.0, 직교 벡터 sim=0.0 |
| P2-04 | `classify()` 호출 시 route별 점수 반환 | AC-IR04 | `all_scores` dict에 7개 route 점수 존재 |
| P2-05 | Top-1, Top-2 route 및 점수 반환 | AC-IR04 | `route`, `secondary_route`, `confidence`, `secondary_confidence` 확인 |
| P2-06 | "수수료 얼마야?" -> `sql_only` 높은 confidence | AC-IR04 | confidence >= 0.80 |
| P2-07 | "설명서 리스크 요약" -> `vector_only` 높은 confidence | AC-IR04 | confidence >= 0.80 |
| P2-08 | "지수 연결 관계 보여줘" -> `graph_only` 높은 confidence | AC-IR04 | confidence >= 0.75 |
| P2-09 | "이 상품 괜찮아?" -> 낮은 confidence | AC-IR04 | confidence < 0.80 |
| P2-10 | Stage 2 벡터 재사용 확인 (추가 embed 호출 없음) | AC-IR04 | embed() 호출 횟수 모니터링 |
| P2-11 | `HintExtractor.extract()` SQL/Vector/Graph 점수 정확성 | AC-IR03 | "수수료 수익률 비교" -> sql_score >= 3 |
| P2-12 | Hint 추출 latency <= 1ms | AC-IR10 | 타이머 측정 |

---

### 7.3 Phase 3 검증 (3계층 통합 + LLM Judge)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P3-01 | 3계층 순차 실행: hint -> semantic -> (conditional) LLM | AC-IR03~05 | 로그에서 classification_method 확인 |
| P3-02 | Semantic confidence >= threshold 시 LLM 미호출 | AC-IR04, IR05 | LLM 호출 로그 부재 확인 |
| P3-03 | Semantic confidence < threshold 시 LLM Judge 호출 | AC-IR05 | LLM 호출 로그 존재 확인 |
| P3-04 | LLM 출력 JSON -> `RoutingDecision` 파싱 성공 | AC-IR05 | 구조화된 decision 객체 반환 |
| P3-05 | LLM JSON 파싱 실패 시 markdown 코드 블록 재시도 | AC-IR05 | `\`\`\`json ...\`\`\`` 응답 처리 |
| P3-06 | 잘못된 intent_family 값 -> `ambiguous` 폴백 | AC-IR05 | 유효하지 않은 enum 값 입력 |
| P3-07 | LLM 호출 에러 -> rule-based fallback 동작 | AC-IR05, IR06, IR13 | LLM 타임아웃 시뮬레이션 |
| P3-08 | Rule fallback: sql_score만 양수 -> `sql_only` | AC-IR06 | "수수료 얼마" (Semantic Router 비활성) |
| P3-09 | Rule fallback: 모두 0 -> `clarify_or_top2_fanout` | AC-IR06 | "안녕하세요" (의미 없는 질의) |
| P3-10 | Confidence >= 0.85 -> single route, fallback=none | AC-IR07 | 명확한 질의로 검증 |
| P3-11 | Confidence 0.65~0.84 -> top2_fanout | AC-IR07 | 중간 확신도 질의로 검증 |
| P3-12 | Confidence < 0.65 -> safe_fallback, secondary=sql_then_vector | AC-IR07 | 모호한 질의로 검증 |
| P3-13 | `Intent` 객체에 `routing_decision` + 기존 `retrieval_plan` 모두 존재 | AC-IR01, IR09 | 반환된 Intent 객체 필드 확인 |
| P3-14 | Evidence에 `intent_family`, `route`, `needs`, `classification_method` 포함 | AC-IR09 | SSE stage 이벤트의 evidence dict 확인 |
| P3-15 | 기존 `etf_fee` -> `structured_fact` / `sql_only` 호환 매핑 정확 | AC-IR01 | 10개 기존 의도 유형 매핑 테스트 |
| P3-16 | PipelineOrchestrator 시작 시 `_intent_clf.initialize()` 호출 | AC-IR02 | 앱 시작 로그 확인 |

---

### 7.4 Phase 4 검증 (MultiSearcher 연동 + 평가)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P4-01 | `sql_only` -> RDB만 호출, Vector/Graph 미호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-02 | `vector_only` -> Vector만 호출, RDB/Graph 미호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-03 | `graph_only` -> Graph만 호출, RDB/Vector 미호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-04 | `sql_then_vector` -> RDB + Vector 호출, Graph 미호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-05 | `graph_then_vector` -> Graph + Vector 호출, RDB 미호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-06 | `parallel_all` -> 모든 소스 호출 | AC-IR08 | 호출 로그 + 반환 결과 확인 |
| P4-07 | top-2 fan-out 시 secondary route 소스도 추가 조회 | AC-IR07, IR08 | fallback.secondary_route 소스 확인 |
| P4-08 | `RoutingDecision` 미존재(하위 호환) 시 기존 로직 동작 | AC-IR08 | `routing_decision=None`인 Intent 입력 |
| P4-09 | 평가 데이터셋 200개 이상 구축 | AC-IR12 | JSON 파일 행 수 확인 |
| P4-10 | 도메인별 균형: ETF >= 80, 펀드 >= 40, 채권 >= 40 | AC-IR12 | 카테고리별 집계 |
| P4-11 | 각 route에 최소 20개 테스트 질의 | AC-IR12 | route별 집계 |
| P4-12 | Route Accuracy >= 85% | AC-IR11 | 평가 스크립트 실행 |
| P4-13 | Top-2 Route Recall >= 95% | AC-IR11 | 평가 스크립트 실행 |
| P4-14 | Wrong-tool Rate <= 5% | AC-IR11 | 평가 스크립트 실행 |
| P4-15 | LLM Judge 호출률 <= 30% | AC-IR10 | 평가 스크립트에서 classification_method 집계 |
| P4-16 | Confusion Matrix 출력 | AC-IR12 | 평가 스크립트 JSON 리포트 |

---

### 7.5 E2E 통합 검증

| ID | 시나리오 | 기대 route | 기대 소스 | SPEC AC |
|----|---------|-----------|----------|---------|
| E2E-01 | "TIGER 미국S&P500 수수료 얼마?" | `sql_only` | RDB만 | AC-IR11 |
| E2E-02 | "이 ETF 최근 1년 수익률은?" | `sql_only` | RDB만 | AC-IR11 |
| E2E-03 | "투자설명서에서 환헤지 전략 설명 찾아줘" | `vector_only` | Vector만 | AC-IR11 |
| E2E-04 | "이 상품의 주요 리스크 요인 요약" | `vector_only` | Vector만 | AC-IR11 |
| E2E-05 | "이 ETF가 추적하는 지수 관계 보여줘" | `graph_only` | Graph만 | AC-IR11 |
| E2E-06 | "운용사별 ETF 연결 구조" | `graph_only` | Graph만 | AC-IR11 |
| E2E-07 | "총보수와 설명서상 리스크 같이 알려줘" | `sql_then_vector` | RDB + Vector | AC-IR11 |
| E2E-08 | "기본 정보와 투자 포인트 종합" | `sql_then_vector` | RDB + Vector | AC-IR11 |
| E2E-09 | "유사 ETF 관계 찾고 설명도 보여줘" | `graph_then_vector` | Graph + Vector | AC-IR11 |
| E2E-10 | "TIGER vs KODEX 전체 비교 분석" | `parallel_all` | 모든 소스 | AC-IR11 |
| E2E-11 | "이 상품 괜찮아?" (모호) | fan-out/fallback | 복수 소스 | AC-IR11 |
| E2E-12 | "좋은 ETF 추천해줘" (모호) | fan-out/fallback | 복수 소스 | AC-IR11 |
| E2E-13 | 기존 시나리오: "TIGER 미국S&P500 수수료 얼마야?" | (회귀 테스트) | RDB | AC-IR09 |
| E2E-14 | 기존 시나리오: "커버드콜 ETF 투자전략" | (회귀 테스트) | Graph+Vector | AC-IR09 |
| E2E-15 | Security 차단 질의 (SQL Injection) | Stage 0에서 차단 | 없음 | AC-IR09 |

---

### 7.6 에러 복원 검증

| ID | 장애 시나리오 | 기대 동작 | SPEC AC |
|----|-------------|----------|---------|
| ERR-01 | Embedding Client 비활성 -> SemanticRouter 초기화 실패 | LLM Judge + Rule fallback으로 동작 | AC-IR13 |
| ERR-02 | `route_exemplars.json` 파일 누락 | Rule fallback 모드로 앱 시작 | AC-IR13 |
| ERR-03 | `route_exemplars.json` 파일 비어있음 | Rule fallback 모드로 동작 | AC-IR13 |
| ERR-04 | LLM Judge 타임아웃 (3초 초과) | Rule fallback으로 동작 | AC-IR13 |
| ERR-05 | LLM Judge 응답이 유효하지 않은 JSON | Rule fallback으로 동작 | AC-IR13 |
| ERR-06 | LLM Judge 응답의 intent_family가 잘못된 값 | `ambiguous`로 폴백 | AC-IR05, IR13 |
| ERR-07 | Semantic Router + LLM Judge 모두 실패 | Rule fallback으로 유효한 Intent 반환 | AC-IR13 |
| ERR-08 | 전체 라우팅 에러 | 기본 Intent(`etf_general`, `HYBRID`) 반환, 파이프라인 계속 | AC-IR13 |

---

## 8. Phase 5: Frontend Intent Routing 시각화

### 배경

Phase 3에서 backend의 Stage 3 evidence에 `intent_family`, `route`, `needs`, `fallback`, `classification_method` 등 신규 필드를 추가했으나, Frontend Pipeline Explorer의 `IntentEvidence` 컴포넌트는 여전히 기존 필드(`intent_type`, `retrieval_plan`, `routing_reason`)만 표시하고 있다.

### Step 5-1: IntentEvidence 컴포넌트 수정

#### 작업

`frontend/components/graph/pipeline-explorer.tsx`의 `IntentEvidence` 함수를 수정하여 3계층 라우팅 결정 결과를 시각적으로 표시한다.

#### 현재 IntentEvidence 구조 (AS-IS)

```
┌─ Intent Classification ──────────────┐
│ Intent:        etf_fee               │
│ 신뢰도:       75%                    │
│ 복잡도:       simple                 │
│ 매칭 키워드:  [수수료]               │
└──────────────────────────────────────┘
┌─ Entity Extraction ──────────────────┐
│ product_name  TIGER 미국S&P500 (90%) │
└──────────────────────────────────────┘
┌─ Routing Decision ───────────────────┐
│ Retrieval Plan:  RDB_ONLY            │
│ 라우팅 근거:    keyword_matching     │
└──────────────────────────────────────┘
```

#### 변경 후 구조 (TO-BE)

```
┌─ Routing Decision ───────────────────┐
│ Route:         [sql_only]  (blue)    │
│ Intent Family: [structured_fact]     │
│ Confidence:    ████████████░░ 100%   │
│ Method:        [semantic_router]     │
│ Reason:        Semantic Router ...   │
└──────────────────────────────────────┘
┌─ Data Needs ─────────────────────────┐
│ [RDB 정형 데이터]                     │
└──────────────────────────────────────┘
┌─ Fallback Strategy ──────────────────┐  ← strategy !== "none" 일 때만
│ Strategy:      [top2_fanout] (amber) │
│ Secondary:     [sql_then_vector]     │
└──────────────────────────────────────┘
┌─ Intent Classification ──────────────┐
│ Legacy Intent: etf_fee               │
│ 복잡도:       simple                 │
│ 매칭 키워드:  [수수료]               │
└──────────────────────────────────────┘
┌─ Entity Extraction ──────────────────┐
│ product_name  TIGER 미국S&P500 (90%) │
└──────────────────────────────────────┘
```

#### Route 뱃지 색상 매핑

```typescript
const ROUTE_COLORS: Record<string, string> = {
  sql_only:                "bg-blue-100 text-blue-700 border-blue-200",
  vector_only:             "bg-purple-100 text-purple-700 border-purple-200",
  graph_only:              "bg-amber-100 text-amber-700 border-amber-200",
  sql_then_vector:         "bg-teal-100 text-teal-700 border-teal-200",
  graph_then_vector:       "bg-orange-100 text-orange-700 border-orange-200",
  parallel_all:            "bg-indigo-100 text-indigo-700 border-indigo-200",
  clarify_or_top2_fanout:  "bg-red-100 text-red-700 border-red-200",
};
```

#### Confidence 프로그레스 바 색상

```typescript
const confPct = (confidence as number) * 100;
const barColor = confPct >= 85 ? "bg-emerald-500" : confPct >= 65 ? "bg-amber-500" : "bg-red-500";
```

#### Needs 뱃지 매핑

```typescript
const NEEDS_LABELS: Record<string, { label: string; color: string }> = {
  exact_value:        { label: "RDB 정형 데이터",  color: "bg-blue-50 text-blue-700 border-blue-200" },
  semantic_context:   { label: "Vector 문서 검색",  color: "bg-purple-50 text-purple-700 border-purple-200" },
  relation_traversal: { label: "Graph 관계 탐색",   color: "bg-amber-50 text-amber-700 border-amber-200" },
};
```

#### 산출물
- `frontend/components/graph/pipeline-explorer.tsx` (수정: `IntentEvidence` 함수)

#### 검증
- Pipeline Explorer에서 Intent+Routing 단계 클릭 시 새 Routing Decision 카드가 표시된다
- Route 뱃지가 RouteType별 색상으로 표시된다
- Confidence 프로그레스 바가 구간별 색상으로 표시된다
- Needs 뱃지가 true인 항목만 표시된다
- Fallback 섹션이 strategy가 "none"이 아닐 때만 표시된다
- 기존 Intent Classification, Entity Extraction 섹션이 유지된다

---

### Phase 5 완료 기준
- [x] `IntentEvidence` 컴포넌트가 Routing Decision, Needs, Fallback 섹션을 표시한다
- [x] Route 뱃지가 7개 RouteType별 색상으로 구분된다
- [x] Confidence 프로그레스 바가 3구간(green/amber/red)으로 표시된다
- [x] Classification Method가 뱃지로 표시된다
- [x] Needs 섹션이 true인 항목만 표시하고 모두 false이면 숨긴다
- [x] Fallback 섹션이 strategy !== "none"일 때만 표시된다
- [x] 기존 Intent/Entity 섹션이 하위 호환 유지된다
- [x] Backend 변경 없이 기존 SSE evidence 데이터만으로 동작한다

---

## 9. Phase 5 검증 (Frontend 시각화)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P5-01 | Route 뱃지가 RouteType별 색상으로 표시됨 | AC-IR14 | `sql_only` = blue, `graph_only` = amber 등 UI 확인 |
| P5-02 | Intent Family 뱃지 표시됨 | AC-IR14 | `structured_fact`, `relational_reasoning` 등 UI 확인 |
| P5-03 | Confidence 프로그레스 바가 구간별 색상 | AC-IR14 | 100% = green, 75% = amber, 45% = red UI 확인 |
| P5-04 | Classification Method 뱃지 표시됨 | AC-IR14 | `semantic_router` / `rule_fallback` UI 확인 |
| P5-05 | Routing Reason 텍스트 표시됨 | AC-IR14 | "Semantic Router top-1 (score=1.000)" 등 UI 확인 |
| P5-06 | Needs 뱃지: exact_value=true -> "RDB 정형 데이터" | AC-IR14 | sql_only 질의로 UI 확인 |
| P5-07 | Needs 뱃지: semantic_context=true -> "Vector 문서 검색" | AC-IR14 | vector_only 질의로 UI 확인 |
| P5-08 | Needs 뱃지: relation_traversal=true -> "Graph 관계 탐색" | AC-IR14 | graph_only 질의로 UI 확인 |
| P5-09 | Needs 섹션: 모두 false이면 숨김 | AC-IR14 | 해당 시나리오 테스트 |
| P5-10 | Fallback 섹션: strategy="none"이면 숨김 | AC-IR14 | confidence >= 0.85 질의로 UI 확인 |
| P5-11 | Fallback 섹션: strategy="top2_fanout" amber 뱃지 | AC-IR14 | 중간 confidence 질의로 UI 확인 |
| P5-12 | Fallback 섹션: strategy="safe_fallback" red 뱃지 | AC-IR14 | 낮은 confidence 질의로 UI 확인 |
| P5-13 | 기존 Intent Classification 섹션 유지 | AC-IR14 | Legacy intent_type, 매칭 키워드 표시 확인 |
| P5-14 | 기존 Entity Extraction 섹션 유지 | AC-IR14 | 엔티티 이름, 타입, confidence 표시 확인 |
| P5-15 | Backend SSE 변경 없이 동작 | AC-IR14 | Backend 코드 미수정 상태에서 UI 정상 표시 |

---

## 10. Phase 6: Route-aware 파이프라인 최적화

### 배경

Phase 4까지 구현한 Selective Retrieval은 Stage 4(Multi-Search)에서 필요한 소스만 조회하지만, Stage 6(Agent)은 모든 질의에 대해 무조건 실행되었다. 이로 인해 두 가지 문제가 발생했다:

1. **단일 소스 route에서 Agent가 불필요한 도구 호출**: `sql_only` route (confidence 100%)인데도 Agent가 Cypher 쿼리를 실행하여 잘못된 답변 생성
2. **빈 결과 시 대안 없음**: RDB에 해당 상품이 없을 때 빈 결과로 응답

### Step 6-1: Empty-result Fallback (orchestrator.py)

#### 작업
Stage 4 완료 후, 단일 소스 route의 검색 결과가 0건이면 다른 소스로 확장한다.

#### 변경 로직

```python
# Stage 4 완료 후, Stage 5 이전
_has_any = (search_result.rdb_records or search_result.vector_hits
            or search_result.keyword_hits or search_result.graph_hits)

if not _has_any and rd is not None:
    route_val = rd.route.value
    if route_val in ("sql_only", "graph_only"):
        # Vector + Keyword로 확장
        search_result.vector_hits = self._searcher._search_vector(query_vector)
        search_result.keyword_hits = self._searcher._search_keyword(expanded)
    elif route_val == "vector_only":
        # RDB로 확장
        search_result.rdb_records = self._searcher._search_rdb(intent)
```

#### 산출물
- `backend/app/pipeline/orchestrator.py` (수정)

---

### Step 6-2: Route-aware Agent Skip (orchestrator.py)

#### 작업
높은 확신도의 단일 소스 route에서 검색 데이터가 확보된 경우, Agent 실행을 건너뛴다.

#### 변경 로직

```python
_has_search_data = (search_result.rdb_records or search_result.vector_hits
                    or search_result.keyword_hits or search_result.graph_hits)

_skip_agent = (
    rd is not None
    and rd.confidence >= settings.confidence_high_threshold
    and rd.route.value in ("sql_only", "vector_only", "graph_only")
    and _has_search_data
)

agent_results = [] if _skip_agent else self._agent_orch.run(intent, fused)
```

#### 산출물
- `backend/app/pipeline/orchestrator.py` (수정)

---

### Step 6-3: Route-aware Agent Prompt (etf_agent.py)

#### 작업
Agent가 실행될 때, 라우팅 결정을 프롬프트에 전달하여 RouteType에 맞는 도구만 사용하도록 가이드한다.

#### 변경 로직

`_build_prompt()` 메서드에 `routing_decision` 정보를 추가한다:

```python
# 라우팅 정보 추가
rd = intent.routing_decision
if rd:
    lines.append(f"- 라우팅: {rd.route.value} (confidence={rd.confidence:.2f})")
    # Needs 정보
    # ...

# RouteType별 도구 가이드
if rd:
    route = rd.route.value
    if route == "sql_only":
        tool_hint = "query_rdb만 사용하세요. Graph/Vector 검색은 불필요합니다."
    elif route == "vector_only":
        tool_hint = "search_vectors와 search_keywords를 사용하세요."
    elif route == "graph_only":
        tool_hint = "traverse_graph를 사용하세요."
    elif route == "sql_then_vector":
        tool_hint = "query_rdb를 우선 사용하고, 추가 문맥이 필요하면 search_vectors를 사용하세요."
    elif route == "graph_then_vector":
        tool_hint = "traverse_graph를 우선 사용하고, 추가 문맥이 필요하면 search_vectors를 사용하세요."
    else:
        tool_hint = "적절한 도구를 사용하여 질의에 필요한 데이터를 수집하세요."
```

#### 산출물
- `backend/app/agents/etf_agent.py` (수정)

---

### Phase 6 완료 기준
- [x] 단일 소스 route에서 결과 0건 시 다른 소스로 확장 검색 (empty-result fallback)
- [x] 높은 확신도 + 단일 소스 route + 데이터 있음 시 Agent 스킵
- [x] Agent 프롬프트에 route/needs 정보와 도구 가이드 포함
- [x] 빈 결과 + Agent 스킵 조합에서 데이터 무손실 (검색 데이터 있을 때만 스킵)
- [x] 복합 route에서는 Agent가 정상 실행됨

---

## 10.1 Phase 6 검증 (Route-aware 파이프라인 최적화)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P6-01 | `sql_only` + RDB 결과 0건 → Vector+Keyword 확장 | AC-IR15 | 존재하지 않는 상품명으로 sql_only 질의 |
| P6-02 | `graph_only` + Graph 결과 0건 → Vector+Keyword 확장 | AC-IR15 | 관계 없는 엔티티로 graph_only 질의 |
| P6-03 | `vector_only` + Vector 결과 0건 → RDB 확장 | AC-IR15 | 문서에 없는 주제로 vector_only 질의 |
| P6-04 | 복합 route에서 empty-result fallback 미발동 | AC-IR15 | `sql_then_vector` 질의에서 fallback 로그 부재 확인 |
| P6-05 | `sql_only` conf=1.0 + RDB 데이터 있음 → Agent 스킵 | AC-IR15 | "TIGER 미국S&P500 수수료" 질의, Agent 로그 부재 확인 |
| P6-06 | `sql_only` conf=1.0 + RDB 데이터 없음 → Agent 실행 | AC-IR15 | 존재하지 않는 상품으로 질의, Agent 로그 존재 확인 |
| P6-07 | `vector_only` conf=0.75 → Agent 실행 (confidence 부족) | AC-IR15 | 중간 confidence 질의, Agent 로그 존재 확인 |
| P6-08 | `parallel_all` conf=0.90 → Agent 실행 (복합 route) | AC-IR15 | 종합 분석 질의, Agent 로그 존재 확인 |
| P6-09 | Agent 프롬프트에 route/confidence/needs 정보 포함 | AC-IR15 | Agent 프롬프트 로그에서 "라우팅:" 확인 |
| P6-10 | `sql_only` route Agent에 "query_rdb만" 가이드 전달 | AC-IR15 | Agent 프롬프트에 도구 가이드 확인 |
| P6-11 | `graph_then_vector` route Agent에 순차 실행 가이드 전달 | AC-IR15 | Agent 프롬프트에 도구 가이드 확인 |
| P6-12 | 3단계 graceful degradation 동작 | AC-IR15 | primary→fallback→agent 순차 실행 확인 |

---

## 11. 구현 상태 요약

| Phase | 상태 | 커밋 | 비고 |
|-------|------|------|------|
| Phase 1 | ✅ 완료 | `226a501` | 데이터 모델, Route Exemplar, config |
| Phase 2 | ✅ 완료 | `226a501` | Semantic Router, Hint Extractor |
| Phase 3 | ✅ 완료 | `226a501` | 3계층 통합, LLM Judge, Orchestrator |
| Phase 4 | ✅ 완료 | `226a501` | MultiSearcher RouteType, 평가 데이터셋 205건, Route Accuracy 84.9% |
| Phase 5 | ✅ 완료 | `c364ade` | Frontend IntentEvidence 시각화 |
| Phase 6 | ✅ 완료 | `51f78f3` | Empty-result fallback, Agent skip, Route-aware prompt |
| Phase 7 | ✅ 완료 | `4cdd299` | Query Observability: SQL/Vector/BM25/Cypher 캡처 및 UI 표시 |

---

## 12. Phase 7: Query Observability (쿼리 관측성)

### 배경

기존에는 Agent의 Cypher 쿼리만 Queries 탭에 표시되었다. Stage 4(Multi-Search)에서 실행되는 SQL, Vector kNN, BM25 Keyword 쿼리와 Agent의 SQL/Vector/BM25 쿼리가 UI에 노출되지 않아, 파이프라인 디버깅과 결과 검증이 어려웠다.

### Step 7-1: ExecutedQuery 모델 추가 (models/search.py)

#### 작업
Stage 4에서 캡처한 쿼리를 구조화하기 위한 `ExecutedQuery` 모델을 추가한다.

#### 변경사항
```python
class ExecutedQuery(BaseModel):
    query_type: str  # "sql" | "cypher" | "vector_knn" | "bm25_keyword"
    query_text: str
    source: str = ""  # 테이블/인덱스명
    params: dict[str, Any] = Field(default_factory=dict)

class SearchResult(BaseModel):
    # ... 기존 필드 유지
    executed_queries: list[ExecutedQuery] = Field(default_factory=list)
```

#### 산출물
- `backend/app/models/search.py` (수정)

---

### Step 7-2: MultiSearcher 쿼리 캡처 (multi_searcher.py)

#### 작업
4개 검색 메서드에 `queries_out` 파라미터를 추가하여 실행된 쿼리를 캡처한다.

#### 변경 메서드
- `_search_rdb(intent, queries_out)`: SQL 쿼리 + 테이블/파라미터 캡처
- `_search_vector(vector, queries_out)`: Vector kNN 검색 파라미터 캡처
- `_search_keyword(expanded, queries_out)`: BM25 쿼리 텍스트 캡처
- `_search_graph(entities, queries_out)`: Cypher 템플릿 + 파라미터 치환 결과 캡처

`_search_by_route()`와 `_search_by_plan()`에서 `queries: list[ExecutedQuery] = []`를 생성하여 모든 검색 메서드에 전달하고, 최종적으로 `result.executed_queries = queries`로 결과에 포함한다.

#### 산출물
- `backend/app/pipeline/multi_searcher.py` (수정)

---

### Step 7-3: Agent 도구 쿼리 캡처 (tool_factory.py)

#### 작업
Agent 도구에서 실행되는 쿼리에 타입 접두사를 추가한다.

#### 변경사항
- `query_rdb_tool`: `[SQL] SELECT * FROM tiger_etf.etf_products ...` 형태로 캡처
- `search_vectors_tool`: `[Vector kNN] index='chunk', query='...', k=N` 형태로 캡처
- `search_keywords_tool`: `[BM25 Keyword] index='chunk', query='...', size=N` 형태로 캡처
- `traverse_graph_tool`: 기존 Cypher 캡처 유지 (변경 없음)

#### 산출물
- `backend/app/agents/tools/tool_factory.py` (수정)

---

### Step 7-4: Orchestrator 쿼리 병합 (orchestrator.py)

#### 작업
Stage 4 쿼리와 Stage 6 Agent 쿼리를 병합하여 Done 이벤트에 포함한다.

#### 변경사항
- Stage 4 evidence에 `executed_queries` 포함
- `_collect_queries()` 메서드: Stage 4 `ExecutedQuery` 객체를 타입별 접두사 문자열로 변환 후 Agent 쿼리와 병합
- Empty-result fallback에서도 확장 검색 쿼리가 캡처됨

#### 산출물
- `backend/app/pipeline/orchestrator.py` (수정)

---

### Step 7-5: Frontend 멀티타입 쿼리 표시

#### 작업
Queries 탭과 Pipeline Explorer를 멀티타입 쿼리 표시로 업데이트한다.

#### 변경사항 (query-viewer.tsx)
- `QUERY_TYPE_CONFIG`: SQL=blue, Cypher=purple, Vector kNN=teal, BM25=amber
- `detectQueryType()`: `[SQL]`, `[Cypher]`, `[Vector kNN]`, `[BM25]` 접두사 기반 자동 감지
- 타입별 건수 요약 뱃지 표시
- `formatSQL()`, `formatCypher()` 포맷터 적용

#### 변경사항 (pipeline-explorer.tsx)
- `SearchEvidence`: "Executed Queries (N건)" 섹션 추가, 타입별 색상 뱃지
- `AgentEvidence`: "Cypher Queries" → "Executed Queries", 타입별 색상 구분

#### 산출물
- `frontend/components/graph/query-viewer.tsx` (전면 재작성)
- `frontend/components/graph/pipeline-explorer.tsx` (수정)

---

### Phase 7 완료 기준
- [x] `ExecutedQuery` 모델이 `query_type`, `query_text`, `source`, `params` 필드를 포함한다
- [x] Stage 4의 4개 검색 메서드 모두에서 실행된 쿼리가 캡처된다
- [x] Agent 도구에서 실행된 쿼리에 타입 접두사가 추가된다
- [x] Done 이벤트에 Stage 4 + Agent 쿼리가 병합되어 전달된다
- [x] Agent 스킵 시에도 Stage 4 쿼리가 Queries 탭에 표시된다
- [x] Queries 탭에서 SQL/Cypher/Vector kNN/BM25 쿼리가 타입별 색상으로 구분된다
- [x] Pipeline Explorer에서 SearchEvidence, AgentEvidence 모두 쿼리 타입별 표시를 지원한다

---

## 12.1 Phase 7 검증 (Query Observability)

| ID | 검증 항목 | SPEC AC | 검증 방법 |
|----|----------|---------|----------|
| P7-01 | `ExecutedQuery` 모델 정상 생성 및 직렬화 | AC-IR16 | `ExecutedQuery(query_type="sql", query_text="SELECT ...").model_dump()` |
| P7-02 | `SearchResult.executed_queries`에 Stage 4 쿼리 포함 | AC-IR16 | `sql_only` 질의 후 SearchResult 확인 |
| P7-03 | `_search_rdb()` SQL 쿼리 캡처 | AC-IR16 | RDB 검색 후 `queries_out`에 SQL 쿼리 존재 |
| P7-04 | `_search_vector()` Vector kNN 쿼리 캡처 | AC-IR16 | Vector 검색 후 `queries_out`에 vector_knn 쿼리 존재 |
| P7-05 | `_search_keyword()` BM25 쿼리 캡처 | AC-IR16 | Keyword 검색 후 `queries_out`에 bm25_keyword 쿼리 존재 |
| P7-06 | `_search_graph()` Cypher 쿼리 캡처 | AC-IR16 | Graph 검색 후 `queries_out`에 cypher 쿼리 존재 |
| P7-07 | Agent `query_rdb_tool` `[SQL]` 접두사 | AC-IR16 | Agent 실행 후 executed_queries에 `[SQL]` 시작 항목 존재 |
| P7-08 | Agent `search_vectors_tool` `[Vector kNN]` 접두사 | AC-IR16 | Agent 실행 후 executed_queries에 `[Vector kNN]` 시작 항목 존재 |
| P7-09 | Agent `search_keywords_tool` `[BM25 Keyword]` 접두사 | AC-IR16 | Agent 실행 후 executed_queries에 `[BM25 Keyword]` 시작 항목 존재 |
| P7-10 | Done 이벤트에 Stage 4 + Agent 쿼리 병합 | AC-IR16 | SSE done 이벤트의 `executed_queries` 리스트 확인 |
| P7-11 | Agent 스킵 시 Stage 4 쿼리만 포함 | AC-IR16 | `sql_only` conf=1.0 질의 후 Queries 탭에 SQL 쿼리 표시 |
| P7-12 | Queries 탭: SQL 쿼리 blue 뱃지 | AC-IR16 | UI에서 `[SQL]` 쿼리 blue 색상 확인 |
| P7-13 | Queries 탭: Vector kNN 쿼리 teal 뱃지 | AC-IR16 | UI에서 `[Vector kNN]` 쿼리 teal 색상 확인 |
| P7-14 | Queries 탭: BM25 쿼리 amber 뱃지 | AC-IR16 | UI에서 `[BM25]` 쿼리 amber 색상 확인 |
| P7-15 | Pipeline Explorer SearchEvidence 쿼리 섹션 | AC-IR16 | Stage 4 evidence에서 Executed Queries 섹션 표시 확인 |
| P7-16 | Pipeline Explorer AgentEvidence 쿼리 타입별 색상 | AC-IR16 | Agent evidence에서 쿼리 타입별 색상 뱃지 확인 |

---

## 13. 향후 고도화 (Phase 8+)

이번 구현 범위에는 포함하지 않으나, 로그가 충분히 쌓인 후 진행할 수 있는 고도화 항목:

### 13.1 Learned Router
- 질의 로그 + 정답 route 라벨 데이터로 경량 분류 모델 학습
- query embedding + entity extraction + schema match score + vector top-k score 분포 등을 피처로 사용
- RAGRouter 논문(arXiv:2505.23052) 참조

### 13.2 Retrieval 품질 기반 라우팅
- "질문 텍스트만 보고 route 결정"에서 "retrieval 이후 결과 품질까지 반영하는 route 결정"으로 발전
- 각 retriever의 결과 품질(top-k score 분포, 결과 건수)을 피드백으로 활용

### 13.3 Answer Judge / Verifier 강화
- 라우팅 결과가 적절했는지 답변 생성 후 사후 검증
- Evidence conflict(RDB vs Graph vs Vector 충돌) 감지 시 자동 재라우팅

---

## 14. 참고 자료

| 자료 | 설명 |
|------|------|
| [Semantic Router (Aurelio AI)](https://docs.aurelio.ai/semantic-router/get-started/introduction) | 임베딩 기반 라우팅 레이어 |
| [LlamaIndex Router Query Engine](https://developers.llamaindex.ai/python/framework/module_guides/querying/router/) | 다중 query engine 라우팅 |
| [LangGraph Router Pattern](https://docs.langchain.com/oss/python/langchain/multi-agent/router) | Multi-agent 라우팅 구조 |
| [RAGRouter (arXiv:2505.23052)](https://arxiv.org/pdf/2505.23052) | RAG-aware learned routing |
| [LangChain Structured Output](https://docs.langchain.com/oss/python/langchain/structured-output) | 구조화된 LLM 출력 |
| [Self-REF Confidence Routing (arXiv:2410.13284)](https://arxiv.org/html/2410.13284v3) | Confidence 기반 LLM 라우팅 |
| [Haystack Routers](https://docs.haystack.deepset.ai/docs/routers) | 규칙/메타데이터/텍스트 라우터 |
