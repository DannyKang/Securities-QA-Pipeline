# Securities Ontology GraphRAG Backend

증권 온톨로지 기반 GraphRAG 엔진의 백엔드 API 서버입니다. 문서 수집 파이프라인과 질의응답(QA) API를 제공합니다.

## 아키텍처

```
┌─────────────────────────────────────────────────┐
│  FastAPI Server (uvicorn :8000)                 │
│                                                 │
│  /v1/chat ──────► Orchestrator (SSE Streaming)  │
│  /v1/pipeline ──► PipelineOrchestrator (Async)  │
└────┬──────┬──────┬──────┬──────┬────────────────┘
     │      │      │      │      │
  Neptune  AOSS  Bedrock  S3   Embedding
  (Graph)  (Vector) (LLM) (Docs) (Titan)
```

### 핵심 모듈

| 모듈 | 설명 |
|------|------|
| `app/core/orchestrator.py` | QA 파이프라인 오케스트레이션 (용어 확장 → 의도 분류 → 검색 → 그래프 탐색 → 답변 생성) |
| `app/agents/` | 도메인별 에이전트 (펀드, 기업, 매크로) |
| `app/pipeline/` | 문서 수집 파이프라인 (분류 → 엔티티 추출 → Neptune 적재 → OpenSearch 인덱싱) |
| `app/clients/` | AWS 서비스 클라이언트 (Neptune, OpenSearch, Bedrock, S3) |
| `app/core/security_filter.py` | 보안 필터 및 RBAC 기반 접근 제어 |

## 사전 요구사항

- Python 3.12+
- AWS 계정 및 아래 서비스 접근 권한:
  - Amazon Neptune (그래프 DB)
  - Amazon OpenSearch Serverless (벡터 검색)
  - Amazon Bedrock (Claude, Titan Embedding)
  - Amazon S3 (문서 저장소)

## 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `NEPTUNE_ENDPOINT` | `localhost` | Neptune 엔드포인트 |
| `NEPTUNE_PORT` | `8182` | Neptune 포트 |
| `OPENSEARCH_ENDPOINT` | - | OpenSearch Serverless 엔드포인트 |
| `OPENSEARCH_INDEX` | `securities-vectors` | OpenSearch 인덱스명 |
| `OPENSEARCH_REGION` | `us-west-2` | OpenSearch 리전 |
| `BEDROCK_REGION` | `us-west-2` | Bedrock 리전 |
| `DOCUMENTS_BUCKET` | - | 원본 문서 S3 버킷 |
| `PARSED_BUCKET` | - | 파싱된 데이터 S3 버킷 |
| `LOG_LEVEL` | `INFO` | 로그 레벨 |

## 로컬 실행

```bash
# 의존성 설치
pip install -e .

# 서버 실행
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Docker 실행

```bash
docker build -t securities-graphrag-backend .
docker run -p 8000:8000 \
  -e NEPTUNE_ENDPOINT=<endpoint> \
  -e OPENSEARCH_ENDPOINT=<endpoint> \
  securities-graphrag-backend
```

## API 엔드포인트

### `GET /`
헬스 체크 (ALB 용)

### `POST /v1/chat`
GraphRAG 기반 질의응답 (SSE 스트리밍)

```json
{
  "messages": [{"role": "user", "content": "삼성전자 펀드의 운용 전략은?"}],
  "persona": "analyst",
  "rag_mode": "graphrag"
}
```

응답은 SSE 형식으로 파이프라인 단계 이벤트(`stage`)와 답변 토큰(`answer`)을 스트리밍합니다.

### `POST /v1/pipeline/run`
문서 수집 파이프라인 실행 (비동기, 202 Accepted)

```json
{
  "s3_keys": ["documents/fund_prospectus.pdf"],
  "force_reprocess": false
}
```

### `GET /v1/pipeline/status/{pipeline_run_id}`
파이프라인 실행 상태 조회

### `GET /v1/pipeline/documents`
적재된 문서 통계 조회

## 테스트

```bash
pip install pytest pytest-asyncio
pytest
```

## QA 파이프라인 흐름

1. **용어 확장** (GlossaryExpander) — 증권 용어 정규화
2. **의도 분류** (IntentClassifier) — Bedrock Claude 기반 의도 파악
3. **하이브리드 검색** (HybridSearcher) — OpenSearch 벡터 + 키워드 RRF 검색
4. **엔트리 해석** (EntryResolver) — 검색 결과에서 그래프 진입점 결정
5. **도메인 에이전트** (FundAgent/CorpAgent/MacroAgent) — 템플릿 라우팅 + 그래프 탐색
6. **답변 생성** (AnswerGenerator) — Bedrock Claude 기반 스트리밍 답변
7. **보안 필터** (SecurityFilter/RbacFilter) — 페르소나 기반 접근 제어
