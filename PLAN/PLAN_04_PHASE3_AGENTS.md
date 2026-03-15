# Implementation Plan - 04. Phase 3: Strands Agent + 그래프 탐색 (Stage 6~7)

## 목표
AWS Strands Agents SDK로 도메인 에이전트를 구현하고, Lexical Graph 구조에 맞는 그래프 탐색과 컨텍스트 정제까지 동작하는 것을 확인한다.

---

## Step 3-1: Agent 도구(Tool) 구현

### 작업
Strands Agent가 사용할 4개 도구를 구현한다. 각 도구는 Phase 1에서 만든 클라이언트를 래핑한다.

### RDB 조회 도구 (rdb_tool.py)
```python
@tool
def query_rdb(ksd_fund_code: str, fields: list[str] = None) -> dict:
    """RDB에서 ETF 상품 마스터 데이터를 조회한다.
    Source of Truth로서 가장 신뢰할 수 있는 데이터이다.
    """
    # RdbClient를 사용하여 상품 정보, 수수료, 수익률, 보유종목 등 조회
    # fields가 지정되면 해당 필드만 반환
```

### 그래프 탐색 도구 (graph_tool.py)
```python
@tool
def traverse_graph(query: str, entity_names: list[str] = None, max_hops: int = 2) -> dict:
    """Neptune Lexical Graph를 OpenCypher로 탐색한다.
    Source -> Chunk -> Entity/Topic 계층 구조를 활용한다.
    """
    # 전략 1: 엔티티명으로 Entity 노드 검색 -> 연결된 Chunk -> Source 탐색
    # 전략 2: 특정 Source에서 파생된 Entity/Topic 수집
    # 결과: SubgraphNode + SubgraphEdge 반환
```

### 벡터 검색 도구 (vector_tool.py)
```python
@tool
def search_vectors(query: str, top_k: int = 5) -> list[dict]:
    """OpenSearch에서 의미적 유사도 기반 벡터 검색을 수행한다.
    chunk 인덱스에서 관련 텍스트 청크를 검색한다.
    """
    # EmbeddingClient로 query를 벡터화
    # OpenSearchClient로 kNN 검색
```

### 키워드 검색 도구 (keyword_tool.py)
```python
@tool
def search_keywords(query: str, top_k: int = 10) -> list[dict]:
    """OpenSearch에서 BM25 키워드 기반 텍스트 검색을 수행한다."""
    # OpenSearchClient로 BM25 검색
```

### 산출물
- `backend/app/agents/tools/rdb_tool.py`
- `backend/app/agents/tools/graph_tool.py`
- `backend/app/agents/tools/vector_tool.py`
- `backend/app/agents/tools/keyword_tool.py`

### 검증
- 각 도구를 독립적으로 호출하여 결과 반환 확인

---

## Step 3-2: OpenCypher 쿼리 템플릿

### 작업
Lexical Graph 구조에 맞는 OpenCypher 쿼리 템플릿을 정의한다.

### aos-neptune에서 확인된 Lexical Graph 구조
```
Source 노드: 원본 문서 (PDF, RDB 변환 텍스트)
  ├── Chunk 노드: 텍스트 청크 (임베딩 벡터 포함)
  │     ├── Entity 노드: 추출된 엔티티 (17 타입: ETF, Stock, Index, ...)
  │     └── Topic 노드: 추출된 주제
  └── Entity 간 Relationship (18 타입: MANAGES, TRACKS, INVESTS_IN, ...)
```

### 핵심 쿼리 템플릿

#### 1. 엔티티 기반 정보 수집
```cypher
// 특정 ETF의 모든 관계 탐색
MATCH (etf)-[r]-(related)
WHERE etf.name CONTAINS $etf_name AND 'ETF' IN labels(etf)
RETURN etf, type(r) AS rel_type, related
LIMIT 50
```

#### 2. Chunk 기반 문서 탐색 (벡터 검색 결과 확장)
```cypher
// 특정 Chunk에서 추출된 Entity/Topic 수집
MATCH (chunk)-[r]->(entity)
WHERE id(chunk) = $chunk_id
RETURN chunk, type(r) AS rel_type, entity, labels(entity) AS entity_labels
```

#### 3. Source 기반 전체 탐색
```cypher
// 특정 문서의 모든 Chunk와 Entity 수집
MATCH (source)-[:HAS_CHUNK]->(chunk)-[r]->(entity)
WHERE source.name CONTAINS $doc_name
RETURN source, chunk, type(r) AS rel_type, entity
LIMIT 100
```

#### 4. 관계 기반 탐색 (크로스 엔티티)
```cypher
// ETF가 투자하는 종목 탐색
MATCH (etf)-[:INVESTS_IN|HOLDS]->(stock)
WHERE etf.name CONTAINS $etf_name AND 'ETF' IN labels(etf)
RETURN etf.name AS etf, stock.name AS stock, labels(stock) AS stock_type
```

#### 5. 멀티홉 탐색
```cypher
// 2-hop: ETF -> 보유종목 -> 해당 종목이 속한 섹터
MATCH (etf)-[:INVESTS_IN|HOLDS]->(stock)-[:BELONGS_TO_SECTOR]->(sector)
WHERE etf.name CONTAINS $etf_name
RETURN etf.name, stock.name, sector.name
```

### 산출물
- `backend/app/agents/cypher_templates.py`

---

## Step 3-3: ETF 도메인 에이전트 (Strands Agent)

### 작업
AWS Strands Agents SDK를 사용하여 ETF 에이전트를 구현한다.

### 에이전트 정의
```python
from strands import Agent

etf_agent = Agent(
    model="apac.anthropic.claude-sonnet-4-20250514-v1:0",
    system_prompt="""당신은 ETF(상장지수펀드) 전문 분석 에이전트입니다.
    사용자 질의에 대해 다음 도구를 활용하여 정확한 정보를 수집합니다.

    데이터 소스 우선순위:
    1. RDB (Source of Truth): 수수료, 수익률, 기준가 등 정형 데이터는 RDB를 먼저 조회합니다.
    2. Graph DB: 문서에서 추출된 구조적 관계, 엔티티 연결 정보를 탐색합니다.
    3. Vector DB: 의미적 유사도 기반으로 관련 문서 청크를 검색합니다.

    수집한 정보를 구조화하여 반환합니다.
    RDB 데이터와 다른 소스 데이터가 충돌하면 RDB 데이터를 우선합니다.""",
    tools=[query_rdb, traverse_graph, search_vectors, search_keywords],
)
```

### 에이전트 호출 흐름
```python
async def process(intent: Intent, fused_result: FusedResult) -> AgentResult:
    # 1. 의도와 검색 결과를 프롬프트로 구성
    # 2. Strands Agent 호출 (도구 자율 선택)
    # 3. 에이전트가 반환한 정보를 AgentResult로 변환
    #    - 수집된 서브그래프
    #    - RDB 데이터
    #    - 사용된 도구 목록
    #    - 에러 정보
```

### AgentResult 모델
```
AgentResult:
  agent_type (str): "etf" | "fund" | "bond"
  subgraph (Subgraph): 수집된 노드/엣지
  rdb_data (list[RdbRecord]): RDB에서 조회한 데이터
  tools_used (list[str]): 사용된 도구 이름 목록
  tool_calls (list[dict]): 각 도구 호출 상세 (입력/출력)
  error (str | None): 에러 메시지
```

### 산출물
- `backend/app/agents/etf_agent.py`

### 검증
- "TIGER 미국S&P500 수수료" 질의 -> 에이전트가 query_rdb 도구 호출 -> 수수료 정보 반환
- "이 ETF의 보유종목 섹터 분석" -> 에이전트가 graph_tool + rdb_tool 호출 -> 서브그래프 반환

---

## Step 3-4: 에이전트 오케스트레이션

### 작업
의도에 따라 적절한 에이전트를 선택하고 실행하는 오케스트레이터를 구현한다.

### 라우팅 로직
```python
def route_agent(intent: Intent) -> list[str]:
    # 현재는 ETF 도메인만 구현
    # 향후 펀드/채권 에이전트 추가 시 여기서 분기
    domain = intent.domains[0] if intent.domains else "etf"
    return [f"{domain}_agent"]

    # 크로스 도메인 예시 (향후):
    # if intent.is_cross_domain:
    #     return ["etf_agent", "bond_agent"]  # 순차 실행
```

### 크로스 도메인 처리
- 첫 번째 에이전트 실행 후 결과(컨텍스트)를 두 번째 에이전트에 전달
- 에이전트 에러 시 체인 중단, 부분 결과 반환

### 산출물
- `backend/app/agents/orchestrator.py`

---

## Step 3-5: Stage 7 — 컨텍스트 정제 (ContextRefiner)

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
    #    - 하위 우선순위 항목부터 제거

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

- [ ] Strands Agent 도구 4개가 독립적으로 동작한다
- [ ] ETF 에이전트가 의도에 따라 적절한 도구를 자율 선택한다
- [ ] OpenCypher 쿼리로 Lexical Graph를 탐색할 수 있다
- [ ] 에이전트 오케스트레이터가 도메인별 라우팅을 수행한다
- [ ] 컨텍스트 정제에서 RDB 데이터가 항상 우선한다
- [ ] "TIGER 미국S&P500 수수료" -> RDB만 조회 -> 정확한 수수료율 포함된 컨텍스트 생성
- [ ] "운용전략 분석해줘" -> 에이전트가 Graph 탐색 + Vector 검색 -> 문서 기반 컨텍스트 생성
