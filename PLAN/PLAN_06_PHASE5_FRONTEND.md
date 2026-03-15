# Implementation Plan - 06. Phase 5: Frontend UI

## 목표
Next.js 기반 채팅 UI, Cytoscape.js 그래프 시각화, 파이프라인 탐색기, 쿼리 뷰어를 구현하여 Backend SSE 스트리밍과 연동한다.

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
│  │ 시나리오 선택   │  │  │ [Graph][Pipeline][Q] ││
│  ├────────────────┤  │  ├──────────────────────┤│
│  │ 메시지 목록     │  │  │                      ││
│  │                │  │  │  Graph / Pipeline     ││
│  │                │  │  │  / Queries Content    ││
│  ├────────────────┤  │  │                      ││
│  │ 입력창         │  │  └──────────────────────┘│
│  └────────────────┘  │                          │
└──────────────────────┴──────────────────────────┘
```

### 전역 상태 (Context)
```typescript
interface AppState {
  scenarioId: string | null;
  activeSubgraph: Subgraph;              // 현재 그래프 데이터
  pipelineStages: StageEvent[];          // 파이프라인 단계 이벤트 (evidence 포함)
  executedQueries: string[];             // Agent가 실행한 OpenCypher 쿼리 목록
  rightPanelTab: "graph" | "pipeline" | "queries";  // 3-탭 구조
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
Backend SSE 스트리밍을 직접 파싱하여 연동한 채팅 UI를 구현한다.

### ChatPanel
```typescript
// Backend SSE를 직접 파싱하여 처리
// - fetch POST /api/chat -> SSE 스트림 수신
// - stage 이벤트: pipelineStages 상태 업데이트 (evidence 포함)
// - answer_chunk: 답변 텍스트 스트리밍
// - done: subgraph, sources, validation, stage_events, executed_queries 추출
// - 새 파이프라인 데이터 도착 시 우측 패널을 Pipeline 탭으로 전환
```

### 메시지 버블 (MessageBubble)
- **사용자 메시지**: 흰색 배경, 우측 정렬
- **AI 답변 메시지**: 회색 배경, 좌측 정렬
  - react-markdown으로 Markdown 렌더링
  - 환각 검증 배지 (High: 녹색, Medium: 노란색, Low: 빨간색) + 점수 표시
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

### 입력창 (ChatInput)
- textarea, Enter 전송, Shift+Enter 줄바꿈
- 로딩 중 비활성화
- 빈 입력 전송 방지

### SSE 데이터 추출
```typescript
// Backend SSE 이벤트 수신 시:
// - "stage" 이벤트 -> pipelineStages 상태 업데이트 (evidence 필드 포함)
// - "agent" 이벤트 -> 에이전트 정보 저장
// - "answer_chunk" -> 답변 텍스트 스트리밍
// - "done" -> subgraph, sources, validation, stage_events, executed_queries 추출
//          -> executedQueries 상태 업데이트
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
- 검증 배지가 신뢰도별 색상으로 표시됨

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

### 노드 스타일링 (Neptune Lexical Graph 계층별)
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

### 노드 라벨 표시 규칙
- `value` -> `name` -> `content` -> `class` -> `labels` 순서로 폴백
- `__` 접두/접미사를 제거하여 사용자 친화적 라벨 (예: `__Entity__` -> `Entity`)
- 긴 라벨은 60자에서 잘라냄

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
- 속도 조절: 0.5x -> 1x -> 2x 순환
- 진행 표시: "Hop 2/5"

### 산출물
- `frontend/components/graph/graph-animation.tsx`
- `frontend/components/graph/animation-controller.tsx`

---

## Step 5-6: 파이프라인 탐색기

### 작업
10-Stage 파이프라인 실행 상황을 실시간 표시하는 탐색기를 구현한다. 각 단계의 evidence 데이터를 단계별 전용 컴포넌트로 렌더링한다.

### 파이프라인 트랙 (PipelineTrack)
```
[Security] -> [Glossary] -> [Embedding] -> [Intent+Routing] -> [Multi-Search] -> [Fusion] -> [Agent] -> [Refine] -> [Generate] -> [Verify]
```

### 상태별 스타일
- pending: 회색, 반투명
- done/pass: 초록색
- active: 파란색, 맥동 애니메이션
- blocked/fail: 빨간색
- 완료/차단 단계: 소요시간(ms) 표시
- 완료/차단 단계만 클릭 가능

### 단계 상세 패널 (StageDetail) -- evidence 기반 렌더링
각 단계 클릭 시 `evidence` dict를 기반으로 단계별 전용 컴포넌트가 상세 정보를 렌더링한다.

| 단계 | evidence 표시 내용 |
|------|------------|
| Security | 입력 질의, 입력 길이, 검사 항목(cypher/sql/prompt injection/length), 통과/차단 결과, 사유 |
| Glossary | 원본 질의, 확장 질의, 적용 동의어, BM25 동의어, 임베딩 텍스트 |
| Embedding | 입력 텍스트, 모델명, 벡터 차원수, 벡터 샘플(처음 5개 값) |
| Intent+Routing | 의도 유형, 신뢰도, 검색 계획(RDB_ONLY/RDB_FIRST/GRAPH/HYBRID), 복잡도, 추출 엔티티(이름/타입/신뢰도), 매칭 키워드, 라우팅 사유 |
| Multi-Search | 소스별(RDB/Keyword/Vector/Graph) 건수, 사용 테이블, 상위 점수/내용 샘플 |
| Fusion | 전략, 중복제거 전/후 건수, RDB 레코드 수, 상위 ranked 항목(소스/점수/내용) |
| Agent | Strands Agent 수, 에이전트별: 타입, 사용 도구, 도구 호출 상세, RDB/그래프 수, 실행 쿼리 샘플 |
| Refine | 컨텍스트 크기(nodes/edges/chunks/rdb), RDB 테이블, 상위 노드(labels/value), 상위 엣지(type), 청크 프리뷰 |
| Generate | 사용 모델, 전달 컨텍스트 크기(rdb/nodes/edges/chunks), 답변 길이 |
| Verify | 소스 신뢰도 점수 + 사유, 주장 커버리지, 수치 정합성, 최종 점수, 신뢰 등급, 산출 공식, 통과 여부 (프로그레스 바로 시각화) |

### 기본 표시 (아무 단계도 미선택)
- 온톨로지 통계 개요 (총 노드/엣지 수 등)

### 산출물
- `frontend/components/graph/pipeline-explorer.tsx`
- `frontend/components/graph/pipeline-track.tsx`
- `frontend/components/graph/stage-detail.tsx`

### 검증
- 10개 단계 배지가 순서대로 표시됨
- SSE 이벤트 수신 시 실시간으로 상태 업데이트
- 완료 단계 클릭 시 evidence 기반 상세 정보 표시
- Intent+Routing에 데이터소스 라우팅 결정이 표시됨
- Agent에 사용된 도구 목록과 도구 호출 상세가 표시됨
- Verify에 3개 하위 점수가 프로그레스 바로 시각화됨

---

## Step 5-7: 쿼리 뷰어 (Query Viewer)

### 작업
Agent가 실행한 OpenCypher 쿼리 목록을 표시하는 Queries 탭을 구현한다.

### 표시 내용
- Agent가 실행한 OpenCypher 쿼리 목록을 번호가 매겨진 카드 형태로 표시
- OpenCypher 키워드(MATCH/WHERE/RETURN/LIMIT)를 줄바꿈으로 포맷팅
- 쿼리가 없을 때 안내 텍스트 표시

### 데이터 소스
- done 이벤트의 `executed_queries` 필드에서 쿼리 목록 추출
- 전역 상태의 `executedQueries`에 저장

### 산출물
- `frontend/components/graph/query-viewer.tsx`

### 검증
- Agent 실행 후 쿼리 목록이 Queries 탭에 표시됨
- 쿼리가 키워드별로 포맷팅되어 가독성 있게 표시됨

---

## Step 5-8: API Route (Backend 브릿지)

### 작업
Next.js API Route에서 Backend SSE를 직접 파싱하여 프론트엔드에 전달한다.

### 변환 규칙
```typescript
// POST /api/chat (Next.js API Route)
// -> Backend POST /v1/chat 호출
// -> SSE 이벤트를 직접 파싱하여 프론트엔드에 전달:

// Backend "answer_chunk" -> 텍스트 스트림 토큰
// Backend "stage"        -> stage 이벤트 (evidence 필드 포함)
// Backend "done"         -> 최종 메타데이터 (subgraph, sources, validation, stage_events, executed_queries)
```

### 에러 처리
- Backend 연결 실패: 에러 메시지를 스트림으로 반환
- Backend 비정상 응답: 상태 코드 + 내용 에러 반환

### 환경변수
- `BACKEND_URL`: Backend 주소 (기본값: `http://localhost:8000`)

### 산출물
- `frontend/app/api/chat/route.ts`

### 검증
- Backend SSE가 프론트엔드에서 올바르게 파싱됨
- stage 이벤트의 evidence 필드가 정상 전달됨
- done 이벤트의 executed_queries가 정상 전달됨
- Backend 연결 실패 시 에러 메시지 표시

---

## Step 5-9: 공통 UI 컴포넌트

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

## Phase 5 완료 기준

- [x] 좌우 분할 레이아웃이 올바르게 표시된다 (45%/55%)
- [x] 작은 화면에서 우측 패널이 숨겨진다
- [x] 답변이 토큰 단위로 실시간 스트리밍 표시된다
- [x] Markdown 렌더링이 올바르게 적용된다 (표, 목록)
- [x] 환각 검증 결과가 색상 배지로 표시된다
- [x] 출처 추적 패널이 펼침/접힘 가능하다
- [x] RDB 출처가 "마스터 데이터"로 별도 구분된다
- [x] Cytoscape.js로 서브그래프가 올바르게 렌더링된다
- [x] Neptune Lexical Graph 계층(Source, Chunk, Entity, Topic)이 시각적으로 구분된다
- [x] 노드 라벨이 value -> name -> content -> class -> labels 순서로 폴백 표시된다
- [x] `__` 접두/접미사가 제거된 사용자 친화적 라벨이 표시된다
- [ ] 그래프 애니메이션이 BFS 순서로 동작한다
- [x] 파이프라인 탐색기가 10개 단계를 evidence와 함께 실시간 표시한다
- [x] 각 단계에서 구조화된 evidence 데이터가 단계별 전용 컴포넌트로 렌더링된다
- [x] Intent+Routing 단계에서 데이터소스 라우팅 결정이 표시된다
- [x] Agent 단계에서 Strands Agent 사용 도구 목록과 도구 호출 상세가 표시된다
- [x] Verify 단계에서 3개 하위 점수가 프로그레스 바로 시각화된다
- [x] Queries 탭에서 Agent 실행 OpenCypher 쿼리가 포맷팅되어 표시된다
- [x] Backend SSE가 직접 파싱되어 프론트엔드에서 올바르게 처리된다
- [x] 시나리오 선택 시 질의가 자동 전송된다
