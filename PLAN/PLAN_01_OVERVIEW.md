# Implementation Plan - 01. Overview & Phases

## 1. 구현 범위 요약

Build Pipeline(aos-neptune)이 이미 구축한 인프라를 활용하여 QA Pipeline의 Frontend와 Backend를 새로 구현한다.

### 이미 존재하는 것 (Build Pipeline에서 제공)
- **Aurora PostgreSQL**: `tiger_etf` 스키마, 6개 테이블 (EtfProduct, EtfDailyPrice, EtfHolding, EtfDistribution, EtfDocument, EtfPerformance)
- **Neptune Graph DB**: AWS GraphRAG Toolkit으로 구축된 Lexical Graph (17개 Entity 타입, 18개 Relationship 타입)
- **OpenSearch Serverless**: `chunk`, `statement` 인덱스 (Titan Embed v2 벡터)
- **Bedrock 모델**: Claude Sonnet (추출/응답), Titan Embed v2 (임베딩)

### 새로 구현할 것
- **Backend**: FastAPI 기반 QA Pipeline (10 Stage) + Strands Agent
- **Frontend**: Next.js 기반 채팅 UI + 그래프 시각화

---

## 2. 구현 Phase

총 5개 Phase로 나눠서 점진적으로 구현한다. 각 Phase는 독립적으로 검증 가능하다.

| Phase | 이름 | 핵심 산출물 | 의존성 |
|-------|------|------------|--------|
| **Phase 1** | 프로젝트 스캐폴딩 + 클라이언트 | Backend/Frontend 프로젝트 구조, 외부 서비스 클라이언트, 설정 | 없음 |
| **Phase 2** | 파이프라인 전반부 (Stage 0~5) | 보안필터, 용어확장, 임베딩, 의도분류+라우팅, 다중소스검색, 결과통합 | Phase 1 |
| **Phase 3** | Strands Agent + 그래프 탐색 (Stage 6~7) | 도메인 에이전트, Lexical Graph 탐색, 컨텍스트 정제 | Phase 2 |
| **Phase 4** | 답변 생성 + 검증 + 스트리밍 (Stage 8~9) | LLM 답변생성, 환각검증, SSE 스트리밍, Chat API | Phase 3 |
| **Phase 5** | Frontend UI | 채팅 UI, 그래프 시각화, 파이프라인 탐색기, 쿼리 뷰어 | Phase 4 |

---

## 3. 기술적 제약사항

### Build Pipeline에서 확인된 사항
- **Neptune 쿼리 언어**: OpenCypher (Gremlin 아님)
- **임베딩 차원**: Titan Embed v2 = 1024차원 (GraphRAG Toolkit 기본값 DEFAULT_EMBEDDINGS_DIMENSIONS=1024)
- **OpenSearch 인덱스**: `chunk`, `statement` (GraphRAG Toolkit이 자동 생성)
- **RDB 스키마**: `tiger_etf` (현재 ETF 도메인만, 향후 펀드/채권 확장)
- **Neptune 접근**: Writer/Reader 분리, HTTPS + IAM SigV4 인증
- **Aurora 접근**: Writer/Reader 분리, IAM 인증 또는 Secrets Manager
- **OpenSearch 접근**: AOSS IAM 인증, VPC 엔드포인트 필요
- **Python 런타임**: Python 3.11 (strands-agents >= 1.0 requires Python >= 3.10)

### 공유 설정 (aos-neptune config.yaml 기준)
```
graph_store: neptune-db://writer-endpoint 또는 neptune-graph://graph-id
graph_store_reader: neptune-db://reader-endpoint
vector_store: https://xxx.aoss.amazonaws.com
database_url: postgresql+psycopg2://user:pass@writer/dbname
database_url_reader: postgresql+psycopg2://user:pass@reader/dbname
aws_region: ap-northeast-2
extraction_llm: us.anthropic.claude-3-7-sonnet-20250219-v1:0
response_llm: apac.anthropic.claude-sonnet-4-20250514-v1:0  # 주의: 반드시 inference profile prefix 필요 (us., apac., eu. 등)
embedding_model: amazon.titan-embed-text-v2:0
```

---

## 4. 디렉토리 구조 (최종 목표)

```
ontology-securities-v2/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI app + lifespan
│   │   ├── config.py                  # Settings (환경변수)
│   │   ├── api/
│   │   │   ├── chat.py                # POST /v1/chat (SSE)
│   │   │   └── health.py             # GET /
│   │   ├── clients/
│   │   │   ├── rdb_client.py          # Aurora PostgreSQL
│   │   │   ├── neptune_client.py      # Neptune OpenCypher
│   │   │   ├── opensearch_client.py   # AOSS vector/text
│   │   │   ├── bedrock_client.py      # LLM 호출
│   │   │   └── embedding_client.py    # Titan Embed
│   │   ├── pipeline/
│   │   │   ├── orchestrator.py        # 10-Stage 오케스트레이션
│   │   │   ├── security_filter.py     # Stage 0
│   │   │   ├── glossary_expander.py   # Stage 1
│   │   │   ├── intent_classifier.py   # Stage 3 (의도+라우팅)
│   │   │   ├── multi_searcher.py      # Stage 4
│   │   │   ├── result_fusioner.py     # Stage 5
│   │   │   ├── context_refiner.py     # Stage 7
│   │   │   ├── answer_generator.py    # Stage 8
│   │   │   └── hallucination_validator.py  # Stage 9
│   │   ├── agents/
│   │   │   ├── etf_agent.py           # ETF Strands Agent
│   │   │   ├── orchestrator.py        # Agent 오케스트레이터
│   │   │   └── tools/
│   │   │       └── tool_factory.py    # @tool 팩토리 (closure 기반 클라이언트 주입)
│   │   ├── models/
│   │   │   ├── intent.py              # 의도, 엔티티, 라우팅
│   │   │   ├── search.py              # 검색 결과
│   │   │   ├── graph.py               # 서브그래프 노드/엣지
│   │   │   ├── response.py            # 파이프라인 이벤트, 답변
│   │   │   └── validation.py          # 검증 결과
│   │   └── data/
│   │       └── glossary.json          # 용어 사전
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── app/
│   │   ├── page.tsx                   # 메인 페이지
│   │   ├── layout.tsx                 # 루트 레이아웃
│   │   ├── globals.css
│   │   └── api/chat/route.ts          # Backend 브릿지 (직접 SSE 파싱)
│   ├── components/
│   │   ├── chat/                      # 채팅 컴포넌트
│   │   ├── graph/                     # 그래프 시각화
│   │   │   ├── graph-visualizer.tsx   # Cytoscape.js 렌더러
│   │   │   ├── pipeline-explorer.tsx  # 파이프라인 탐색기
│   │   │   ├── pipeline-track.tsx     # 단계 배지 트랙
│   │   │   ├── stage-detail.tsx       # 단계별 evidence 상세
│   │   │   └── query-viewer.tsx       # Agent 실행 쿼리 뷰어
│   │   └── ui/                        # 공통 UI
│   ├── lib/
│   │   ├── types.ts                   # 타입 정의
│   │   ├── context.tsx                # 전역 상태
│   │   ├── scenarios.ts               # 테스트 시나리오
│   │   └── graph-utils.ts             # 그래프 유틸
│   ├── package.json
│   ├── next.config.ts
│   └── Dockerfile
├── SPEC/                              # 요구사항 SPEC (기존)
├── PLAN/                              # 구현 계획 (현재 문서)
└── README.md
```
