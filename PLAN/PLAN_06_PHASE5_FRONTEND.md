# Implementation Plan - 06. Phase 5: Frontend UI

## 목표
Next.js 기반 채팅 UI, Cytoscape.js 그래프 시각화, 파이프라인 탐색기를 구현하여 Backend SSE 스트리밍과 연동한다.

---

## Step 5-1: 레이아웃 + 상태 관리

### 작업
좌우 분할 레이아웃과 전역 상태 관리를 구현한다.

### 레이아웃 구조
```
┌─────────────────────────────────────────────────┐
│  Header (앱 제목)                                │
├──────────────────────┬──────────────────────────┤
│  Chat Panel (45%)    │  Right Panel (55%)        │
│  ┌────────────────┐  │  ┌──────────────────────┐│
│  │ 시나리오 선택   │  │  │ [Graph] [Pipeline]   ││
│  ├────────────────┤  │  ├──────────────────────┤│
│  │ 메시지 목록     │  │  │                      ││
│  │                │  │  │  Graph / Pipeline     ││
│  │                │  │  │  Content              ││
│  ├────────────────┤  │  │                      ││
│  │ 입력창         │  │  └──────────────────────┘│
│  └────────────────┘  │                          │
└──────────────────────┴──────────────────────────┘
```

### 전역 상태 (Context)
```typescript
interface AppState {
  scenarioId: string | null;
  activeSubgraph: Subgraph;          // 현재 그래프 데이터
  pipelineStages: StageEvent[];      // 파이프라인 단계 이벤트
  rightPanelTab: "graph" | "pipeline";
}
```

### 반응형 처리
- `md` 이상: 좌우 분할 (45%/55%)
- `md` 미만: 왼쪽 채팅 패널만 표시, 우측 패널 숨김

### 에러 경계
- 앱 전체에 Error Boundary 적용
- 에러 발생 시 안내 메시지 + 재시도 버튼

### 산출물
- `frontend/app/layout.tsx`
- `frontend/app/page.tsx`
- `frontend/lib/context.tsx`
- `frontend/lib/types.ts`
- `frontend/components/ui/error-boundary.tsx`

---

## Step 5-2: 채팅 컴포넌트

### 작업
Vercel AI SDK의 useChat 훅으로 Backend SSE 스트리밍을 연동한 채팅 UI를 구현한다.

### ChatPanel
```typescript
// useChat 훅으로 Backend와 SSE 통신
// - api: "/api/chat" (Next.js API Route)
// - body: { user_id }
// - onFinish: 서브그래프/출처/검증 결과 추출
```

### 메시지 버블 (MessageBubble)
- **사용자 메시지**: 흰색 배경, 우측 정렬
- **AI 답변 메시지**: 회색 배경, 좌측 정렬
  - react-markdown으로 Markdown 렌더링
  - 환각 검증 배지 (High: 녹색, Medium: 노란색, Low: 빨간색)
  - 출처 추적 패널 (펼침/접힘)

### Markdown 렌더링
- GitHub Flavored Markdown 지원 (표, 목록, 코드)
- `<<CITE:...>>` 인용 태그 제거
- `[출처: ...]` 태그를 클릭 가능한 버튼으로 변환
- 표(Table)는 가로 스크롤 가능한 컨테이너로 감싸기

### 출처 추적 패널 (MessageTrace)
- 펼침/접힘 토글
- 각 출처: 데이터 소스 배지(RDB/Graph/Vector) + 노드 타입 + 텍스트
- RDB 출처는 "마스터 데이터" 라벨로 구분
- JSON 텍스트는 키-값 배지 쌍으로 렌더링
- 인용 클릭 시 해당 출처로 스크롤 + 하이라이트 (3초 후 해제)

### 입력창 (ChatInput)
- textarea, Enter 전송, Shift+Enter 줄바꿈
- 로딩 중 비활성화
- 빈 입력 전송 방지

### SSE 데이터 추출
```typescript
// Backend SSE 이벤트 수신 시:
// - "stage" 이벤트 -> pipelineStages 상태 업데이트
// - "agent" 이벤트 -> 에이전트 정보 저장
// - "answer_chunk" -> 답변 텍스트 스트리밍
// - "done" -> subgraph, sources, validation 추출
//          -> 자동으로 Pipeline 탭 전환
```

### 산출물
- `frontend/components/chat/chat-panel.tsx`
- `frontend/components/chat/message-bubble.tsx`
- `frontend/components/chat/message-trace.tsx`
- `frontend/components/chat/chat-input.tsx`

### 검증
- 답변이 토큰 단위로 스트리밍 표시됨
- Markdown 테이블, 목록이 올바르게 렌더링됨
- 출처 패널 펼침/접힘 동작
- 인용 클릭 시 하이라이트 + 자동 해제

---

## Step 5-3: 시나리오 선택

### 작업
테스트/데모용 시나리오 프리셋 UI를 구현한다.

### 시나리오 데이터
```typescript
interface Scenario {
  id: string;
  category: "etf" | "fund" | "bond";
  label: string;
  query: string;
}

// 예시:
// { id: "etf_fee", category: "etf", label: "수수료 조회", query: "TIGER 미국S&P500 수수료 얼마야?" }
// { id: "etf_strategy", category: "etf", label: "운용전략 분석", query: "TIGER 미국S&P500 운용전략을 분석해줘" }
// { id: "etf_compare", category: "etf", label: "상품 비교", query: "TIGER vs KODEX 미국S&P500 비교" }
```

### UI 구조
- 2단계 칩: 카테고리 칩 (ETF/펀드/채권) -> 개별 시나리오 칩
- 카테고리별 색상 구분
- 시나리오 칩 클릭 시 해당 질의를 자동 전송

### 산출물
- `frontend/components/chat/scenario-selector.tsx`
- `frontend/lib/scenarios.ts`

---

## Step 5-4: 그래프 시각화

### 작업
Cytoscape.js + react-cytoscapejs로 Lexical Graph 서브그래프를 시각화한다.

### 그래프 렌더링 (GraphVisualizer)
```typescript
// Cytoscape.js 설정
// - 레이아웃: fcose (Force-directed)
// - CSR Only: dynamic import (next/dynamic, ssr: false)
// - 서브그래프 변경 시 새로 렌더링
```

### 노드 스타일링 (Lexical Graph 계층별)
```
Source (문서):    사각형, 파란색 계열, 큰 크기
Chunk (텍스트):   원형, 회색 계열, 중간 크기
Entity (엔티티):  다이아몬드, 도메인별 색상, 중간 크기
  - ETF:         주황/금색 계열
  - Stock:       녹색 계열
  - Index:       보라색 계열
  - Company:     청록색 계열
  - 기타 Entity: 기본 색상
Topic (토픽):     삼각형, 분홍색 계열, 작은 크기
```

### 엣지 스타일링
- 일반 엣지: 실선, 회색
- Bridge (크로스 도메인) 엣지: 점선, 연한 회색
- 엣지 라벨: relationship type 표시

### 인터랙션
- 줌/패닝 지원
- 빈 그래프 시 안내 텍스트 표시: "질문을 입력하면 관련 지식 그래프가 표시됩니다"

### 산출물
- `frontend/components/graph/graph-visualizer.tsx`
- `frontend/lib/graph-utils.ts` (Cytoscape 스타일, 데이터 변환)

### 검증
- 서브그래프가 노드/엣지로 올바르게 렌더링됨
- Lexical Graph 계층(Source, Chunk, Entity, Topic)이 시각적으로 구분됨
- 줌/패닝 동작
- 그래프 업데이트 시 새로 렌더링

---

## Step 5-5: 그래프 애니메이션

### 작업
서브그래프 표시 시 BFS 확장 애니메이션을 구현한다.

### 애니메이션 순서
1. 중심 노드 등장
2. BFS 1-hop 노드/엣지 등장
3. BFS 2-hop 이상 순차 등장
4. 나머지 연결되지 않은 노드
5. 나머지 엣지
6. 완료 이벤트

### 시각 효과
- 노드 활성화: 금색 테두리 + 오버레이 (glow)
- 제약 차단: 빨간 테두리 (shake)
- 엣지 탐색: 금색 굵은 선 (highlight)
- 병합: 녹색 테두리 (merge-fade)

### 타이밍
- 노드 간 기본 간격: 150ms
- 엣지 간 간격: 90ms (노드의 60%)
- 속도 배율 적용

### 제어기 (AnimationController)
- 재생/일시정지 버튼
- 다음 단계 건너뛰기
- 초기화 버튼
- 속도 조절: 0.5x → 1x → 2x 순환
- 진행 표시: "Hop 2/5"

### 산출물
- `frontend/components/graph/graph-animation.tsx`
- `frontend/components/graph/animation-controller.tsx`

---

## Step 5-6: 파이프라인 탐색기

### 작업
10-Stage 파이프라인 실행 상황을 실시간 표시하는 탐색기를 구현한다.

### 파이프라인 트랙 (PipelineTrack)
```
[Security] → [Glossary] → [Embedding] → [Intent+Routing] → [Multi-Search] → [Fusion] → [Agent] → [Refine] → [Generate] → [Verify]
```

### 상태별 스타일
- pending: 회색, 반투명
- done/pass: 초록색
- active: 파란색, 맥동 애니메이션
- blocked/fail: 빨간색
- 완료/차단 단계: 소요시간(ms) 표시
- 완료/차단 단계만 클릭 가능

### 단계 상세 패널 (StageDetail)
각 단계 클릭 시 표시되는 내용:

| 단계 | 표시 내용 |
|------|----------|
| Security | 통과/차단 상태, 차단 사유, 검사 체크리스트 |
| Glossary | 원본 vs 확장 질의, 동의어 매핑, 추출 엔티티 |
| Embedding | 모델명, 벡터 차원수, 텍스트 길이 |
| Intent+Routing | 의도 + 신뢰도 바, 엔티티, **라우팅 결정** (RDB_ONLY 등) |
| Multi-Search | **소스별 결과 구분**: RDB/Keyword/Vector/Graph 탭 |
| Fusion | RRF 전략, RDB 우선 처리 현황, 상위 K개 |
| Agent | Strands Agent 이름, 도구 목록, 수집 노드/엣지 수 |
| Refine | 정제 전/후 크기, 충돌 해소 내역 |
| Generate | 사용 모델, 복잡도, 컨텍스트 크기 |
| Verify | 신뢰 등급 배지, 소스 신뢰도/주장 커버리지/수치 정합성 |

### 기본 표시 (아무 단계도 미선택)
- 온톨로지 통계 개요 (총 노드/엣지 수 등)

### 산출물
- `frontend/components/graph/pipeline-explorer.tsx`
- `frontend/components/graph/pipeline-track.tsx`
- `frontend/components/graph/stage-detail.tsx`

### 검증
- 10개 단계 배지가 순서대로 표시됨
- SSE 이벤트 수신 시 실시간으로 상태 업데이트
- 완료 단계 클릭 시 상세 정보 표시
- Intent+Routing에 라우팅 결정이 표시됨
- Agent에 사용된 도구 목록이 표시됨

---

## Step 5-7: API Route (Backend 브릿지)

### 작업
Next.js API Route에서 Backend SSE를 Vercel AI SDK 형식으로 변환한다.

### 변환 규칙
```typescript
// POST /api/chat (Next.js API Route)
// -> Backend POST /v1/chat 호출
// -> SSE 이벤트 변환:

// Backend "answer_chunk" -> AI SDK 텍스트 스트림 토큰
// Backend "stage"        -> AI SDK 데이터 어노테이션 (누적)
// Backend "done"         -> AI SDK 메시지 어노테이션 (최종)
```

### 에러 처리
- Backend 연결 실패: 에러 메시지를 스트림으로 반환
- Backend 비정상 응답: 상태 코드 + 내용 에러 반환

### 환경변수
- `BACKEND_URL`: Backend 주소 (기본값: `http://localhost:8000`)

### 산출물
- `frontend/app/api/chat/route.ts`

### 검증
- Backend SSE가 Vercel AI SDK 형식으로 올바르게 변환됨
- useChat 훅에서 답변 스트리밍이 정상 동작
- Backend 연결 실패 시 에러 메시지 표시

---

## Step 5-8: 공통 UI 컴포넌트

### 작업
Tailwind CSS 기반 공통 UI 컴포넌트를 구현한다.

### 컴포넌트 목록
- Badge: 상태/카테고리 표시용 배지
- Button: 기본 버튼 (variant: primary/secondary/ghost)
- Tabs: 탭 전환
- Select: 드롭다운
- ScrollArea: 커스텀 스크롤 영역
- Separator: 구분선
- Tooltip: 툴팁

### 산출물
- `frontend/components/ui/badge.tsx`
- `frontend/components/ui/button.tsx`
- `frontend/components/ui/tabs.tsx`
- 기타 공통 컴포넌트

---

## Step 5-9: UI 개선 (이모지/아이콘/마크다운)

### 작업
사용자 경험 개선을 위한 시각적 요소 추가 및 마크다운 렌더링 향상

### Markdown 렌더링 개선
- **remark-gfm 플러그인** 추가: GitHub Flavored Markdown 지원
  - 표(Tables), 체크리스트, 취소선 등 확장 기능
  - 더 나은 목록 및 링크 렌더링
- **Tailwind Typography**: prose 클래스로 타이포그래피 향상
  - 가독성 좋은 본문 텍스트 스타일링
  - 코드 블록, 인용구 스타일링

### 이모지/아이콘 추가
다음 UI 요소에 이모지/아이콘 추가:

#### 헤더 및 카테고리
- **앱 헤더**: 📊 아이콘 추가
- **카테고리 칩**:
  - 📈 ETF
  - 💰 펀드
  - 🏛️ 채권

#### 파이프라인 단계
각 단계별 이모지 표시:
- 🛡️ Security Filter
- 📖 Glossary Expander
- 🧮 Embedding
- 🎯 Intent + Routing
- 🔍 Multi-Search
- 🔀 Fusion
- 🤖 Agent
- ✨ Refine
- 💬 Generate
- ✅ Verify

#### 검증 배지
- ✅ HIGH (높은 신뢰도)
- ⚠️ MEDIUM (중간 신뢰도)
- ❌ LOW (낮은 신뢰도)

#### 데이터 소스 타입
- 🗄️ RDB (Master Data)
- 🕸️ Graph (Knowledge Graph)
- 🔍 Vector (Semantic Search)

#### 빈 상태 (Empty States)
- 그래프 없음: "질문을 입력하면 관련 지식 그래프가 표시됩니다" (관련 이모지 추가)
- 파이프라인 미실행: 설명적인 이모지와 안내 문구

### 채팅 패널 시각적 개선
- **그라디언트 헤더**: 채팅 패널 상단에 그라디언트 배경
- **로딩 애니메이션**: 점(dot) 애니메이션으로 LLM 응답 대기 표시
- 더 부드러운 메시지 전환 효과

### 그래프/파이프라인 탭
- 탭에 아이콘 추가하여 시각적 구분 강화

### 산출물
- 기존 컴포넌트 개선 (chat-panel, pipeline-track, stage-detail 등)
- remark-gfm 의존성 추가 (package.json)
- Tailwind prose 설정 (@tailwindcss/typography)

### 검증
- [ ] Markdown 테이블, 체크리스트, 취소선이 올바르게 렌더링됨
- [ ] 파이프라인 단계에 이모지가 표시됨
- [ ] 카테고리 칩에 도메인별 아이콘이 표시됨
- [ ] 검증 배지에 신뢰도별 아이콘이 표시됨
- [ ] 데이터 소스 타입별 아이콘이 표시됨
- [ ] 로딩 애니메이션이 부드럽게 동작함

---

## Phase 5 완료 기준

- [ ] 좌우 분할 레이아웃이 올바르게 표시된다 (45%/55%)
- [ ] 작은 화면에서 우측 패널이 숨겨진다
- [ ] 답변이 토큰 단위로 실시간 스트리밍 표시된다
- [ ] Markdown 렌더링이 올바르게 적용된다 (표, 목록)
- [ ] 환각 검증 결과가 색상 배지로 표시된다
- [ ] 출처 추적 패널이 펼침/접힘 가능하다
- [ ] RDB 출처가 "마스터 데이터"로 별도 구분된다
- [ ] Cytoscape.js로 서브그래프가 올바르게 렌더링된다
- [ ] Lexical Graph 계층(Source, Chunk, Entity, Topic)이 시각적으로 구분된다
- [ ] 그래프 애니메이션이 BFS 순서로 동작한다
- [ ] 파이프라인 탐색기가 10개 단계를 실시간 표시한다
- [ ] Intent+Routing 단계에서 라우팅 결정이 표시된다
- [ ] Agent 단계에서 사용된 도구 목록이 표시된다
- [ ] Backend SSE가 Vercel AI SDK 형식으로 올바르게 변환된다
- [ ] 시나리오 선택 시 질의가 자동 전송된다
