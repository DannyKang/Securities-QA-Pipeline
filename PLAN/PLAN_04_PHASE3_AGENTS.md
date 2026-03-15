# Implementation Plan - 04. Phase 3: Strands Agent + 그래프 탐색 (Stage 6~7)

## 목표
AWS Strands Agents SDK로 도메인 에이전트를 구현하고, Lexical Graph 구조에 맞는 그래프 탐색과 컨텍스트 정제까지 동작하는 것을 확인한다.

---

## Step 3-1: Agent 도구 팩토리 (tool_factory.py)

### 작업
Strands Agent가 사용할 4개 도구를 **팩토리 함수 + closure 패턴**으로 구현한다. 클라이언트 의존성은 closure를 통해 주입하여, `@tool` 데코레이터가 만드는 함수 시그니처에는 LLM이 사용할 파라미터만 노출한다.

### 핵심 설계: 팩토리 패턴
```python
from strands import tool

def create_tools(rdb_client, neptune_client, opensearch_client, embedding_client) -> tuple[list, ResultCollector]:
    """4개 @tool 함수와 ResultCollector를 생성한다.
    클라이언트 인스턴스는 closure로 캡처된다."""

    collector = ResultCollector()

    @tool(name="query_rdb", description="RDB(관계형 데이터베이스)에서 ETF/펀드 마스터 데이터를 조회합니다...")
    def query_rdb_tool(product_name: str, fields: str = "") -> str:
        """product_name: 조회할 상품명 (예: 'TIGER 미국S&P500')
        fields: 조회할 필드 (빈 문자열이면 전체 조회)"""
        collector.tools_used.append("query_rdb")
        product = rdb_client.get_product_by_name(product_name)
        # ... 결과를 collector.rdb_data에 추가
        return json.dumps(result, default=str, ensure_ascii=False)

    @tool(name="traverse_graph", description="Neptune Knowledge Graph(Lexical Graph)를 탐색합니다...")
    def traverse_graph_tool(entity_name: str) -> str:
        """entity_name: 탐색할 엔티티명 (상품명, 기업명, 지표명 등)"""
        collector.tools_used.append("traverse_graph")
        names = _search_variants(entity_name)  # 이름 변형 생성 (공백 제거, 약어 등)
        # ... Cypher 쿼리 실행, 결과를 collector.subgraph_nodes/edges에 추가
        # ... 실행된 쿼리를 collector.executed_queries에 추가
        return f"그래프 탐색 결과: 노드 {len(nodes)}개, 엣지 {len(edges)}개"

    @tool(name="search_vectors", description="OpenSearch 벡터 검색(kNN)으로 의미적 유사도 기반 검색...")
    def search_vectors_tool(query: str, top_k: int = 5) -> str:
        collector.tools_used.append("search_vectors")
        vector = embedding_client.embed(query)
        # ... kNN 검색 수행
        return json.dumps(results, ensure_ascii=False)

    @tool(name="search_keywords", description="OpenSearch BM25 키워드 검색으로 정확한 용어 매칭...")
    def search_keywords_tool(query: str, top_k: int = 10) -> str:
        collector.tools_used.append("search_keywords")
        # ... BM25 검색 수행
        return json.dumps(results, ensure_ascii=False)

    return [query_rdb_tool, traverse_graph_tool, search_vectors_tool, search_keywords_tool], collector
```

### ResultCollector 모델
```python
class ResultCollector:
    """도구 호출 결과를 구조화하여 수집하는 공유 컨테이너."""
    subgraph_nodes: list[dict]      # 서브그래프 노드
    subgraph_edges: list[dict]      # 서브그래프 엣지
    rdb_data: list[dict]            # RDB 조회 결과
    executed_queries: list[str]     # 실행된 OpenCypher 쿼리 (포맷팅 포함)
    tools_used: list[str]           # 사용된 도구 이름
    tool_calls: list[dict]          # 도구 호출 상세 (입력/출력/소요시간)

    def reset(self):
        """각 요청 시작 시 이전 결과를 초기화한다."""
```

### 이름 변형 검색 (_search_variants)
```python
def _search_variants(entity_name: str) -> list[str]:
    """Neptune value 속성에서 검색할 이름 변형을 생성한다.
    예: 'TIGER 미국S&P500' -> ['TIGER 미국S&P500', 'TIGER미국S&P500', 'TIGER 미국 S&P500', ...]
    """
```

### 쿼리 포맷팅 (_format_query)
```python
def _format_query(query_template: str, params: dict) -> str:
    """OpenCypher 쿼리 템플릿에 파라미터를 치환하여 표시용 문자열을 생성한다.
    Frontend Queries 탭에서 사용자에게 보여줄 형태."""
```

### 산출물
- `backend/app/agents/tools/tool_factory.py`

### 검증
- 각 도구를 독립적으로 호출하여 결과 반환 확인
- ResultCollector에 결과가 정상 누적되는지 확인

---

## Step 3-2: OpenCypher 쿼리 템플릿

### 작업
Lexical Graph 구조에 맞는 OpenCypher 쿼리 템플릿을 정의한다. 템플릿은 tool_factory.py의 traverse_graph_tool 내부에서 사용된다.

### aos-neptune에서 확인된 Lexical Graph 구조
```
Source 노드: 원본 문서 (PDF, RDB 변환 텍스트)
  ├── Chunk 노드: 텍스트 청크 (임베딩 벡터 포함)
  │     ├── Entity 노드: 추출된 엔티티 (17 타입: ETF, Stock, Index, ...)
  │     └── Topic 노드: 추출된 주제
  └── Entity 간 Relationship (18 타입: MANAGES, TRACKS, INVESTS_IN, ...)
```

### 핵심 쿼리 템플릿 (traverse_graph_tool에서 사용)

#### 1. 엔티티 value 속성 기반 검색
```cypher
MATCH (n)
WHERE n.value CONTAINS $name
RETURN n, labels(n) AS labels
LIMIT 30
```

#### 2. 엔티티 중심 1-hop 탐색
```cypher
MATCH (n)-[r]-(m)
WHERE id(n) = $node_id
RETURN n, r, m, labels(n) AS n_labels, labels(m) AS m_labels
LIMIT 50
```

#### 3. Chunk 기반 문서 탐색 (벡터 검색 결과 확장)
```cypher
MATCH (chunk)-[r]->(entity)
WHERE id(chunk) = $chunk_id
RETURN chunk, type(r) AS rel_type, entity, labels(entity) AS entity_labels
```

#### 4. Source 기반 전체 탐색
```cypher
MATCH (source)-[:HAS_CHUNK]->(chunk)-[r]->(entity)
WHERE source.name CONTAINS $doc_name
RETURN source, chunk, type(r) AS rel_type, entity
LIMIT 100
```

### 산출물
- 쿼리 템플릿은 `tool_factory.py` 내 traverse_graph_tool에 직접 포함

---

## Step 3-3: ETF 도메인 에이전트 (Strands Agent)

### 작업
AWS Strands Agents SDK를 사용하여 ETF 에이전트를 구현한다. 에이전트는 요청별로 `strands.Agent` 인스턴스를 생성하며, 도구와 ResultCollector는 EtfAgent 인스턴스 수준에서 공유한다.

### 에이전트 클래스 구조
```python
from strands import Agent
from app.agents.tools.tool_factory import create_tools, ResultCollector

ETF_SYSTEM_PROMPT = """당신은 ETF(상장지수펀드) 전문 분석 에이전트입니다.
사용자 질의에 대해 도구를 활용하여 정확한 정보를 수집합니다.

## 데이터 소스 우선순위
1. **RDB** (Source of Truth): 수수료, 수익률, 기준가, 배당 등 정형 데이터는 반드시 query_rdb를 먼저 호출합니다.
2. **Graph DB**: 투자전략, 섹터 구성, 엔티티 간 관계 등 구조적 정보는 traverse_graph로 탐색합니다.
3. **Vector DB**: 투자설명서 등 비정형 문서에서 관련 정보가 필요하면 search_vectors를 사용합니다.
4. **Keyword**: 정확한 용어/고유명사 검색이 필요하면 search_keywords를 사용합니다.

## 도구 체이닝
- 그래프에서 발견된 상품명으로 query_rdb를 추가 호출하여 정형 데이터를 보강하세요.
- 엔티티가 없더라도 질의의 핵심 키워드로 traverse_graph나 search_vectors를 호출하세요.

수집한 정보를 구조화하여 반환합니다.
RDB 데이터와 다른 소스 데이터가 충돌하면 RDB 데이터를 우선합니다."""

class EtfAgent:
    def __init__(self, rdb, neptune, opensearch, embedding, model_id: str) -> None:
        self._tools, self._collector = create_tools(rdb, neptune, opensearch, embedding)
        self._model_id = model_id

    def process(self, intent: Intent, fused: FusedResult) -> AgentResult:
        self._collector.reset()
        prompt = self._build_prompt(intent, fused)
        agent = Agent(
            model=self._model_id,
            system_prompt=ETF_SYSTEM_PROMPT,
            tools=self._tools,
            callback_handler=None,
        )
        agent(prompt)  # LLM이 자율적으로 도구를 선택/체이닝
        # ResultCollector에서 결과 수집하여 AgentResult 구성
        return self._build_result()
```

### 프롬프트 구성 (_build_prompt)
```python
def _build_prompt(self, intent: Intent, fused: FusedResult) -> str:
    """의도 분석, 추출 엔티티, 검색 컨텍스트를 포함한 에이전트 프롬프트를 구성한다.
    - 원본 질의 (intent.original_query)
    - 의도 유형, 검색 계획
    - 추출된 엔티티 목록
    - Stage 4~5의 검색 결과 요약 (RDB 레코드, 상위 검색 결과)
    - 엔티티가 없는 경우 핵심 키워드 기반 검색 지시
    """
```

### AgentResult 모델
```
AgentResult:
  agent_type (str): "etf" | "fund" | "bond"
  subgraph (Subgraph): 수집된 노드/엣지
  rdb_data (list[RdbRecord]): RDB에서 조회한 데이터
  tools_used (list[str]): 사용된 도구 이름 목록
  tool_calls (list[dict]): 각 도구 호출 상세 (이름/입력/소요시간)
  executed_queries (list[str]): 실행된 OpenCypher 쿼리 (포맷팅된 표시용)
  error (str | None): 에러 메시지
```

### 산출물
- `backend/app/agents/etf_agent.py`

### 검증
- "TIGER 미국S&P500 수수료" -> 에이전트가 query_rdb 도구를 자율 선택 -> 수수료 정보 반환
- "커버드콜 ETF 투자전략" -> 에이전트가 traverse_graph + search_vectors + query_rdb를 자율 체이닝
- tool_calls에 각 호출 상세가 기록됨
- executed_queries에 실행된 Cypher 쿼리가 포맷팅되어 기록됨

---

## Step 3-4: 에이전트 오케스트레이션

### 작업
의도에 따라 적절한 에이전트를 선택하고 실행하는 오케스트레이터를 구현한다.

### 오케스트레이터 구조
```python
class AgentOrchestrator:
    def __init__(self, rdb, neptune, opensearch, embedding, model_id: str) -> None:
        self._etf_agent = EtfAgent(rdb, neptune, opensearch, embedding, model_id)
        # 향후: self._fund_agent = FundAgent(...)
        # 향후: self._bond_agent = BondAgent(...)

    def run(self, intent: Intent, fused: FusedResult) -> list[AgentResult]:
        # 현재는 ETF 도메인만 구현
        domain = intent.domains[0] if intent.domains else "etf"
        if domain == "etf":
            return [self._etf_agent.process(intent, fused)]
        return [self._etf_agent.process(intent, fused)]  # 폴백
```

### 크로스 도메인 처리 (향후)
- 첫 번째 에이전트 실행 후 결과(컨텍스트)를 두 번째 에이전트에 전달
- 에이전트 에러 시 체인 중단, 부분 결과 반환

### PipelineOrchestrator에서의 초기화
```python
# pipeline/orchestrator.py에서:
from app.config import settings

# 의도 분류: LLM 폴백용 모델
self._intent_clf = IntentClassifier(
    bedrock_client=bedrock,
    model_id=settings.intent_model_id,  # INTENT_LLM 또는 RESPONSE_LLM
)

# 에이전트: Strands Agent용 모델
self._agent_orch = AgentOrchestrator(
    rdb, neptune, opensearch, embedding,
    model_id=settings.agent_model_id,  # AGENT_LLM 또는 RESPONSE_LLM
)
```

### 모델 설정 해소 규칙
```
settings.agent_model_id  = AGENT_LLM  || RESPONSE_LLM
settings.intent_model_id = INTENT_LLM || RESPONSE_LLM
```
모든 역할이 동일 모델을 사용하려면 `RESPONSE_LLM`만 설정하면 된다.

### 산출물
- `backend/app/agents/orchestrator.py`

---

## Step 3-5: Stage 7 -- 컨텍스트 정제 (ContextRefiner)

### 작업
에이전트 결과 + Stage 5 통합 결과를 합쳐서 LLM 컨텍스트에 적합한 크기로 정제한다.

### 정제 로직
```python
def refine(agent_results: list[AgentResult], fused: FusedResult, intent: Intent) -> RefinedContext:
    # 1. 데이터 병합
    #    - 에이전트의 서브그래프 합집합 병합 (노드 ID 중복 제거)
    #    - RDB 데이터 병합 (에이전트 + Stage 5)
    #    - 검색 결과 Chunk 텍스트 포함

    # 2. RDB 충돌 해소 (Source of Truth)
    #    - 같은 속성에 대해 RDB 값과 Graph/Vector 값이 다르면 RDB 값 채택
    #    - 충돌 내역 기록 (검증 단계에서 활용)

    # 3. 크기 제한 (Pruning)
    #    - 의도별 컨텍스트 크기 상한 적용
    #    - 우선순위: RDB 데이터 (항상 유지) > 엔티티 관련 노드 > 키워드 매칭 노드
    #    - 한국어 조사 제거 후 키워드 비교
    #    - 하위 우선순위 항목부터 제거
    #    - 양쪽 끝점이 모두 남아있는 엣지만 유지

    # 4. 출력: RefinedContext
```

### RefinedContext 모델
```
RefinedContext:
  rdb_data (list[RdbRecord]): RDB 마스터 데이터 (항상 포함)
  subgraph (Subgraph): 정제된 서브그래프
  text_chunks (list[str]): 관련 텍스트 청크
  conflicts_resolved (list[dict]): RDB 충돌 해소 내역
  context_size (dict): {nodes, edges, chunks, rdb_records}
```

### 산출물
- `backend/app/pipeline/context_refiner.py`

### 검증
- RDB 데이터가 정제 후에도 항상 유지됨
- 노드 수가 상한을 넘지 않음
- 충돌 해소 내역이 기록됨

---

## Phase 3 완료 기준

- [x] Strands Agent 도구 4개가 tool_factory.py에서 closure 패턴으로 생성되어 독립적으로 동작한다
- [x] ETF 에이전트가 의도에 따라 적절한 도구를 LLM 기반으로 자율 선택한다
- [x] 에이전트가 도구 체이닝을 수행한다 (예: traverse_graph -> query_rdb)
- [x] OpenCypher 쿼리로 Lexical Graph를 탐색할 수 있다
- [x] 실행된 OpenCypher 쿼리가 executed_queries로 추적된다
- [x] 에이전트 오케스트레이터가 도메인별 라우팅을 수행한다
- [x] 컨텍스트 정제에서 RDB 데이터가 항상 우선한다
- [x] "TIGER 미국S&P500 수수료" -> RDB만 조회 -> 정확한 수수료율 포함된 컨텍스트 생성
- [x] "커버드콜 ETF 투자전략" -> 에이전트가 Graph 탐색 + Vector 검색 + RDB 체이닝 -> 문서 기반 컨텍스트 생성
