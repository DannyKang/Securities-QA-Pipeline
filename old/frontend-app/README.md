# Securities Ontology GraphRAG Frontend

증권 온톨로지 GraphRAG 엔진의 프론트엔드 인터페이스입니다. 채팅 기반 QA와 그래프 시각화를 제공하는 듀얼 패널 레이아웃으로 구성되어 있습니다.

## 기술 스택

- **Next.js 15** (App Router, Turbopack)
- **React 19**
- **Tailwind CSS** + shadcn/ui 컴포넌트
- **Cytoscape.js** — 온톨로지 그래프 시각화
- **Vercel AI SDK** — 스트리밍 채팅 UI

## 화면 구성

```
┌──────────────────────────────────────────────┐
│  Securities Ontology GraphRAG  [페르소나 선택] │
├─────────────────────┬────────────────────────┤
│  시나리오 프리셋     │                        │
│  ─────────────────  │   그래프 시각화 /       │
│                     │   파이프라인 탐색기     │
│  채팅 패널          │                        │
│  (SSE 스트리밍)     │   (Cytoscape.js)       │
│                     │                        │
├─────────────────────┴────────────────────────┤
│  GraphRAG │ Persona: 애널리스트 │ v0.1.0     │
└──────────────────────────────────────────────┘
```

### 주요 컴포넌트

| 컴포넌트 | 설명 |
|----------|------|
| `components/chat/ChatPanel` | 채팅 메시지 목록 및 입력 |
| `components/chat/MessageTrace` | 파이프라인 단계별 실행 트레이스 표시 |
| `components/graph/GraphPanel` | 그래프/파이프라인 탭 전환 패널 |
| `components/graph/GraphVisualizer` | Cytoscape.js 기반 서브그래프 렌더링 |
| `components/graph/PipelineExplorer` | 파이프라인 단계별 상세 정보 |
| `components/controls/PersonaSwitcher` | 페르소나 전환 (애널리스트/투자자/컴플라이언스/발표자) |
| `components/controls/ScenarioPresets` | 시나리오 프리셋 선택 |

## 사전 요구사항

- Node.js 20+
- 백엔드 서버 실행 중 (기본: `http://localhost:8000`)

## 환경 변수

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `GRAPHRAG_BACKEND_URL` | `http://localhost:8000` | 백엔드 API URL |
| `BACKEND_URL` | `http://localhost:8000` | 백엔드 API URL (대체) |

## 로컬 실행

```bash
# 의존성 설치
npm install

# 개발 서버 실행 (Turbopack)
npm run dev
```

브라우저에서 `http://localhost:3000` 접속

## Docker 실행

```bash
docker build -t securities-graphrag-frontend .
docker run -p 3000:3000 \
  -e GRAPHRAG_BACKEND_URL=http://backend:8000 \
  securities-graphrag-frontend
```

## 테스트

```bash
# 전체 테스트
npm test

# 감시 모드
npm run test:watch
```

## 페르소나별 동작

| 페르소나 | 설명 | 접근 범위 |
|----------|------|-----------|
| 애널리스트 | 증권 분석가 | 전체 데이터 접근 |
| 투자자 | 개인/기관 투자자 | 공개 데이터 위주 |
| 컴플라이언스 | 규제/준법감시 | 규정 관련 데이터 |
| 발표자 | 데모 발표용 | 전체 접근 + 파이프라인 시각화 |

## 백엔드 연동

프론트엔드는 `/api/chat` Next.js Route Handler를 통해 백엔드의 `/v1/chat` SSE 스트림을 Vercel AI SDK 데이터 스트림 형식으로 변환하여 전달합니다.

```
Browser → Next.js /api/chat → Backend /v1/chat (SSE) → Orchestrator
```
