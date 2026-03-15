# Securities QA Pipeline (v2)

증권 상품(ETF/펀드/채권) GraphRAG 기반 QA 시스템입니다.
AWS GraphRAG Toolkit이 구축한 Lexical Graph와 Aurora PostgreSQL 마스터 데이터를 활용하여 자연어 질의에 정확한 답변을 생성합니다.

## 시스템 아키텍처

```
                        ┌──────────────┐
                        │   사용자      │
                        └──────┬───────┘
                               │
                        ┌──────▼───────┐
                        │  ALB Ingress  │
                        └──┬────────┬──┘
                           │        │
               /v1/*       │        │  /*
          ┌────────────────▼┐    ┌──▼──────────────────┐
          │  Backend (FastAPI)│    │  Frontend (Next.js)  │
          │  :8000           │◄───│  :3000               │
          └──┬──┬──┬──┬─────┘    └──────────────────────┘
             │  │  │  │
     ┌───────┘  │  │  └───────┐
     ▼          ▼  ▼          ▼
  Aurora     Neptune  AOSS    Bedrock
  (RDB/SoT)  (Graph) (Vector) (LLM)
```

### 데이터 계층 우선순위

| 우선순위 | 데이터 소스 | 역할 |
|---------|------------|------|
| 1 (최고) | Aurora PostgreSQL (RDB) | Source of Truth — 수수료, 수익률, NAV 등 정형 마스터 데이터 |
| 2 | Neptune (Lexical Graph) | 문서에서 추출된 엔티티/관계 구조 정보 |
| 3 | OpenSearch (Vector/Keyword) | 의미 유사도 + BM25 텍스트 검색 |

## 프로젝트 구조

```
.
├── backend/                    # FastAPI 백엔드
│   ├── app/
│   │   ├── main.py             # FastAPI 앱 + lifespan
│   │   ├── config.py           # 환경변수 설정
│   │   ├── api/
│   │   │   ├── health.py       # GET / 헬스체크
│   │   │   └── chat.py         # POST /v1/chat (SSE 스트리밍)
│   │   ├── clients/            # 외부 서비스 클라이언트
│   │   │   ├── rdb_client.py   # Aurora PostgreSQL (tiger_etf 스키마)
│   │   │   ├── neptune_client.py   # Neptune OpenCypher
│   │   │   ├── opensearch_client.py # AOSS kNN + BM25
│   │   │   ├── bedrock_client.py    # Bedrock LLM
│   │   │   └── embedding_client.py  # Titan Embed v2 (1024차원)
│   │   ├── pipeline/           # 10-Stage QA 파이프라인
│   │   │   ├── orchestrator.py          # 전체 오케스트레이션 + SSE
│   │   │   ├── security_filter.py       # Stage 0: 보안 필터
│   │   │   ├── glossary_expander.py     # Stage 1: 용어 확장
│   │   │   ├── intent_classifier.py     # Stage 3: 의도 분류 + 라우팅
│   │   │   ├── multi_searcher.py        # Stage 4: 다중 소스 검색
│   │   │   ├── result_fusioner.py       # Stage 5: RDB 우선 결과 통합
│   │   │   ├── context_refiner.py       # Stage 7: 컨텍스트 정제
│   │   │   ├── answer_generator.py      # Stage 8: LLM 답변 생성
│   │   │   └── hallucination_validator.py # Stage 9: 환각 검증
│   │   ├── agents/             # Strands Agent
│   │   │   ├── etf_agent.py    # ETF 도메인 에이전트
│   │   │   ├── orchestrator.py # 에이전트 라우팅
│   │   │   ├── cypher_templates.py # OpenCypher 쿼리 템플릿
│   │   │   └── tools/          # 에이전트 도구 (RDB/Graph/Vector/Keyword)
│   │   ├── models/             # Pydantic v2 데이터 모델
│   │   └── data/glossary.json  # 용어 사전
│   └── pyproject.toml
├── frontend/                   # Next.js 프론트엔드
│   ├── app/
│   │   ├── page.tsx            # 좌우 분할 메인 페이지
│   │   ├── layout.tsx          # 루트 레이아웃
│   │   └── api/chat/route.ts   # Backend SSE 브릿지
│   ├── components/
│   │   ├── chat/               # 채팅 UI (패널, 버블, 입력, 시나리오)
│   │   └── graph/              # 그래프 시각화 + 파이프라인 탐색기
│   └── lib/                    # 타입, 상태, 유틸
├── SPEC/                       # 요구사항 명세
└── PLAN/                       # 구현 계획
```

## 10-Stage QA 파이프라인

```
질의 → [0.Security] → [1.Glossary] → [2.Embedding] → [3.Intent+Routing]
     → [4.Multi-Search] → [5.Fusion] → [6.Agent] → [7.Refine]
     → [8.Generate] → [9.Verify] → 답변 (SSE 스트리밍)
```

### 의도 기반 데이터소스 라우팅 (Stage 3)

| 질의 유형 | 라우팅 | 데이터 소스 |
|-----------|--------|------------|
| 수수료/수익률/NAV/배당 | RDB_ONLY | Aurora PostgreSQL만 조회 |
| 보유종목/상품 개요 | RDB_FIRST | RDB 우선 + 필요시 문서 보강 |
| 운용전략 분석 | GRAPH | Lexical Graph 탐색 |
| 상품 비교/리스크 | HYBRID | RDB + Graph + Vector 전체 |

## 기술 스택

| 레이어 | 기술 |
|--------|------|
| Frontend | Next.js, React, Cytoscape.js, Vercel AI SDK |
| Backend | FastAPI, Python, Pydantic v2 |
| RDB | Aurora PostgreSQL (`tiger_etf` 스키마) |
| Graph DB | Amazon Neptune (OpenCypher, Lexical Graph) |
| Vector/Keyword | Amazon OpenSearch Serverless (kNN + Nori BM25) |
| LLM | Amazon Bedrock (Claude Sonnet) |
| Embedding | Amazon Titan Embed Text v2 (1024차원) |
| Agent | AWS Strands Agents SDK |

## 사전 조건

Build Pipeline([aos-neptune](../mirae-graphrag/aos-neptune))이 아래 인프라를 이미 구축했어야 합니다:

- **Aurora PostgreSQL**: `tiger_etf` 스키마, 6개 테이블 (etf_products, etf_daily_prices, etf_holdings, etf_distributions, etf_documents, etf_performance)
- **Neptune Graph DB**: Lexical Graph (17개 Entity 타입, 18개 Relationship 타입)
- **OpenSearch Serverless**: `chunk`, `statement` 인덱스 (임베딩 벡터 포함)

## 로컬 개발

### 환경변수 설정

```bash
# backend/.env
DATABASE_URL=postgresql+psycopg2://user:pass@writer-endpoint:5432/mirae_etf
DATABASE_URL_READER=postgresql+psycopg2://user:pass@reader-endpoint:5432/mirae_etf
GRAPH_STORE=neptune-db://your-neptune-endpoint
VECTOR_STORE=https://your-collection.ap-northeast-2.aoss.amazonaws.com
AWS_REGION=ap-northeast-2
RESPONSE_LLM=us.anthropic.claude-3-7-sonnet-20250219-v1:0
EMBEDDING_MODEL=amazon.titan-embed-text-v2:0
```

### Backend 실행

```bash
cd backend
pip install -e .
uvicorn app.main:app --reload --port 8000
```

헬스체크: `curl http://localhost:8000/`

### Frontend 실행

```bash
cd frontend
npm install
npm run dev
```

브라우저에서 http://localhost:3000 접속

### API 테스트

```bash
# SSE 스트리밍 응답
curl -N -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"TIGER 미국S&P500 수수료 얼마야?"}]}'
```

## 문서

- [SPEC/](SPEC/) — 요구사항 명세 (Backend, Frontend, Acceptance Criteria)
- [PLAN/](PLAN/) — 5-Phase 구현 계획
