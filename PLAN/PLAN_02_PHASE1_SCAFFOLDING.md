# Implementation Plan - 02. Phase 1: 프로젝트 스캐폴딩 + 클라이언트

## 목표
Backend/Frontend 프로젝트 뼈대를 생성하고, 모든 외부 서비스 클라이언트가 연결되어 동작하는 것을 확인한다.

---

## Step 1-1: Backend 프로젝트 생성

### 작업
1. `backend/` 디렉토리 생성
2. `pyproject.toml` 작성

### pyproject.toml 핵심 의존성
```
python >= 3.10  # strands-agents 라이브러리가 3.10+ 필요, 런타임은 3.11 사용
fastapi
uvicorn[standard]
pydantic >= 2.0
pydantic-settings
sqlalchemy >= 2.0
psycopg2-binary
boto3
opensearch-py
requests
strands-agents >= 1.0         # AWS Strands Agents SDK
strands-agents-tools >= 0.1   # Strands 기본 도구
```

### 산출물
- `backend/pyproject.toml`
- `backend/app/__init__.py`

### 검증
- `python3.11 -m pip install -e .` 성공

---

## Step 1-2: 설정 관리 (config.py)

### 작업
1. Pydantic BaseSettings 기반 설정 클래스 작성
2. aos-neptune의 config.yaml과 호환되는 환경변수명 사용

### 설정 항목

| 환경변수 | 타입 | 설명 | 기본값 |
|----------|------|------|--------|
| DATABASE_URL | str | Aurora PostgreSQL Writer | - |
| DATABASE_URL_READER | str | Aurora PostgreSQL Reader | DATABASE_URL |
| GRAPH_STORE | str | Neptune Writer 엔드포인트 | - |
| GRAPH_STORE_READER | str | Neptune Reader 엔드포인트 | GRAPH_STORE |
| VECTOR_STORE | str | OpenSearch AOSS 엔드포인트 | - |
| AWS_REGION | str | AWS 리전 | ap-northeast-2 |
| RESPONSE_LLM | str | 답변 생성용 LLM 모델 ID (기본 폴백) | apac.anthropic.claude-sonnet-4-20250514-v1:0 |
| AGENT_LLM | str | Strands Agent용 LLM 모델 ID | (비면 RESPONSE_LLM 사용) |
| INTENT_LLM | str | 의도 분류 LLM 폴백용 모델 ID | (비면 RESPONSE_LLM 사용) |
| EMBEDDING_MODEL | str | 임베딩 모델 ID | amazon.titan-embed-text-v2:0 |
| EMBEDDING_DIMENSION | int | 임베딩 벡터 차원 | 1024 |
| EMBEDDING_CACHE_SIZE | int | LRU 캐시 크기 | 256 |
| VECTOR_SEARCH_TOP_K | int | 벡터 검색 상위 K | 5 |
| RRF_K | int | RRF 파라미터 | 60 |
| INTENT_CONFIDENCE_THRESHOLD | float | 의도 분류 임계값 | 0.5 |
| MAX_QUERY_LENGTH | int | 질의 최대 길이 | 2000 |
| NEPTUNE_TIMEOUT | int | Neptune 타임아웃(초) | 30 |
| LOG_LEVEL | str | 로그 레벨 | INFO |

### 산출물
- `backend/app/config.py`

### 검증
- 환경변수 없이 기본값 로드 확인
- `.env` 파일에서 로드 확인

---

## Step 1-3: RDB 클라이언트

### 작업
1. SQLAlchemy 엔진 + 세션 관리 (Writer/Reader 분리)
2. aos-neptune의 `tiger_etf.models`를 **import하지 않고**, 동일 테이블을 읽기 전용으로 접근
3. 커넥션 풀 설정 (pool_size=5, max_overflow=10, pool_pre_ping=True)
4. **SSL 인증서 요구사항**: Aurora PostgreSQL 연결 시 `certs/global-bundle.pem` 필요

### 핵심 메서드
```python
class RdbClient:
    def get_product_by_code(ksd_fund_code: str) -> dict | None
    def get_product_by_name(name_ko: str) -> dict | None
    def search_products(query: str, limit: int = 10) -> list[dict]
    def get_holdings(ksd_fund_code: str, as_of_date: date = None) -> list[dict]
    def get_performance(ksd_fund_code: str) -> dict | None
    def get_daily_price(ksd_fund_code: str, limit: int = 30) -> list[dict]
    def get_distributions(ksd_fund_code: str) -> list[dict]
```

### 참조
- aos-neptune `src/tiger_etf/models.py`의 테이블 구조
- 스키마: `tiger_etf`, 테이블: `etf_products`, `etf_holdings`, `etf_performance`, `etf_daily_prices`, `etf_distributions`, `etf_documents`

### 산출물
- `backend/app/clients/rdb_client.py`

### 검증
- `get_product_by_name("TIGER 미국S&P500")` 호출하여 RDB 레코드 반환 확인

---

## Step 1-4: Neptune 클라이언트 (OpenCypher)

### 작업
1. Neptune HTTPS 엔드포인트에 IAM SigV4 인증으로 OpenCypher 쿼리 실행
2. Writer/Reader 분리 지원
3. 응답 JSON 파싱

### 핵심 메서드
```python
class NeptuneClient:
    def execute(query: str, params: dict = None) -> list[dict]
    def execute_batch(queries: list[tuple[str, dict]]) -> list[list[dict]]
    def ping() -> bool
    def get_stats() -> dict  # 노드/엣지 수 통계
```

### OpenCypher 쿼리 패턴 (aos-neptune에서 확인)
```cypher
-- 노드 수 통계
MATCH (n) RETURN labels(n) AS labels, count(n) AS cnt

-- 엣지 수 통계
MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt

-- 엔티티 검색
MATCH (n) WHERE n.name CONTAINS $name RETURN n LIMIT $limit

-- 관계 탐색
MATCH (n)-[r]->(m) WHERE id(n) = $node_id RETURN n, r, m
```

### Neptune 엔드포인트 형식
- Neptune Database: `https://{cluster-endpoint}:8182/openCypher`
- Neptune Analytics: `https://{graph-id}.{region}.neptune-graph.amazonaws.com/openCypher`
- aos-neptune 설정에서 `neptune-db://` 또는 `neptune-graph://` 프리픽스 사용

### 산출물
- `backend/app/clients/neptune_client.py`

### 검증
- `get_stats()` 호출하여 노드/엣지 수 반환 확인
- 간단한 MATCH 쿼리 실행 확인

---

## Step 1-5: OpenSearch 클라이언트

### 작업
1. AOSS IAM 인증 기반 접속
2. BM25 텍스트 검색 (Nori 기반)
3. kNN 벡터 검색 (1024차원, Titan Embed v2 기준)
4. RRF(Reciprocal Rank Fusion) 합산

### 핵심 메서드
```python
class OpenSearchClient:
    def search_knn(index: str, vector: list[float], k: int, filter: dict = None) -> list[dict]
    def search_text(index: str, query: str, size: int, filter: dict = None) -> list[dict]
    def search_by_entity(index: str, entity_name: str, size: int) -> list[dict]
    def reciprocal_rank_fusion(result_lists: list[list[dict]], k_rrf: int = 60) -> list[dict]
```

### OpenSearch 인덱스 (aos-neptune GraphRAG Toolkit이 생성)
- `chunk`: 문서 청크 + 임베딩 벡터
- `statement`: 추출된 명제 + 임베딩 벡터

### 산출물
- `backend/app/clients/opensearch_client.py`

### 검증
- `chunk` 인덱스에 kNN 검색 수행하여 결과 반환 확인
- BM25 텍스트 검색 수행 확인

---

## Step 1-6: Bedrock/Embedding 클라이언트

### 작업
1. BedrockClient: LLM 호출 + 스트리밍 + 재시도
2. EmbeddingClient: Titan Embed v2 벡터 생성 + LRU 캐시
3. **Graceful Degradation 구현**:
   - 모든 클라이언트 init()에 try/except 적용하여 서비스 장애 시에도 파이프라인이 계속 진행
   - BedrockClient: `available` 속성으로 사용 가능 여부 확인
   - EmbeddingClient: 비활성화 시 zero vector (1024차원) 반환
   - NeptuneClient: execute() 호출 시 비활성화면 빈 리스트 반환
   - OpenSearchClient: 모든 메서드가 비활성화 시 빈 리스트 반환

### 핵심 메서드
```python
class BedrockClient:
    def invoke(model_id, messages, system, max_tokens, temperature) -> dict
    def invoke_stream(model_id, messages, system, max_tokens, temperature) -> AsyncGenerator

class EmbeddingClient:
    def embed(text: str) -> list[float]  # 1024차원 벡터
```

### 주의사항
- aos-neptune에서 사용 중인 모델 ID와 동일하게 설정
- 임베딩 차원: 1024 (GraphRAG Toolkit DEFAULT_EMBEDDINGS_DIMENSIONS 기본값)

### 산출물
- `backend/app/clients/bedrock_client.py`
- `backend/app/clients/embedding_client.py`

### 검증
- 텍스트 임베딩 생성 + 캐시 확인
- LLM 호출 + 스트리밍 확인

---

## Step 1-7: FastAPI 앱 뼈대

### 작업
1. `main.py`: lifespan 핸들러에서 모든 클라이언트 초기화/해제
2. `api/health.py`: `GET /` 헬스체크
3. CORS 설정

### lifespan 초기화 순서
1. Settings 로드
2. RDB 엔진 + 세션 생성
3. NeptuneClient 초기화
4. OpenSearchClient 초기화
5. BedrockClient + EmbeddingClient 초기화
6. 모든 클라이언트를 app.state에 저장

**Graceful Degradation**: 각 클라이언트 초기화를 try/except로 감싸서, 일부 서비스가 사용 불가능해도 파이프라인이 계속 진행되도록 구현. 비활성화된 서비스는 empty/default 값 반환.

### 산출물
- `backend/app/main.py`
- `backend/app/api/health.py`

### 검증
- `python3.11 -m uvicorn app.main:app --port 8000` 기동 성공
- `GET /` -> `{"status": "ok"}` 응답 확인

---

## Step 1-8: Frontend 프로젝트 생성

### 작업
1. `npx create-next-app@latest frontend` (App Router, TypeScript, Tailwind, ESLint)
2. 추가 의존성 설치

### 의존성
```
@ai-sdk/react, ai              # Vercel AI SDK
cytoscape, cytoscape-fcose      # 그래프 시각화
react-cytoscapejs               # React 바인딩
react-markdown                  # Markdown 렌더링
lucide-react                    # 아이콘
tailwindcss-animate             # 애니메이션
@tailwindcss/typography         # 타이포그래피
```

### 산출물
- `frontend/` 디렉토리 전체 (Next.js 프로젝트)
- `frontend/package.json`

### 검증
- `npm run dev` -> http://localhost:3000 접근 성공

---

## Phase 1 완료 기준

- [x] Backend가 포트 8000에서 기동되고 헬스체크가 응답한다
- [x] RDB에서 ETF 상품 데이터를 조회할 수 있다
- [x] Neptune에서 OpenCypher 쿼리를 실행하고 노드/엣지 통계를 확인할 수 있다
- [x] OpenSearch에서 chunk 인덱스에 kNN/BM25 검색이 동작한다
- [x] Bedrock에서 LLM 호출과 임베딩 생성이 동작한다
- [x] Frontend가 포트 3000에서 기동된다
