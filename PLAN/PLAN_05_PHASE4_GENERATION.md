# Implementation Plan - 05. Phase 4: 답변 생성 + 검증 + 스트리밍 (Stage 8~9)

## 목표
정제된 컨텍스트로 LLM 답변을 생성하고, 환각 검증 후 SSE 스트리밍으로 전달하는 Chat API를 완성한다.

---

## Step 4-1: Stage 8 -- 답변 생성 (AnswerGenerator)

### 작업
정제된 컨텍스트(RDB 데이터 + 서브그래프 + 텍스트 청크)를 기반으로 LLM이 한국어 답변을 생성한다.

### 컨텍스트 직렬화
```python
def serialize_context(refined: RefinedContext, intent: Intent) -> str:
    # 1. RDB 데이터 직렬화 (최상단 배치)
    #    - 불필요한 메타데이터 제거 (created_at, updated_at 등)
    #    - 긴 값 잘라내기 (description 등 500자 상한)
    #    - "## 마스터 데이터 (Source of Truth)" 헤더로 구분

    # 2. 서브그래프 직렬화
    #    - 노드: 타입별 그룹핑, 주요 속성만 포함
    #    - 엣지: source -> target (type) 형태
    #    - "## 그래프 데이터" 헤더

    # 3. 텍스트 청크 직렬화
    #    - 청크별 출처 표시 (Source 문서명)
    #    - "## 관련 문서" 헤더
```

### 시스템 프롬프트
```
당신은 증권 상품 전문 분석가입니다.
아래 컨텍스트 데이터에 근거하여 사용자 질문에 한국어로 답변하세요.

규칙:
1. "마스터 데이터 (Source of Truth)" 섹션의 수치는 반드시 정확하게 인용하세요.
2. 컨텍스트에 없는 정보는 추측하지 마세요.
3. 답변에 사용한 데이터의 출처를 [출처: RDB/마스터데이터], [출처: 투자설명서] 등으로 표시하세요.
4. 표(Table)를 활용하여 수치 데이터를 정리하세요.
```

### 스트리밍 생성
```python
async def generate(refined: RefinedContext, intent: Intent) -> AsyncGenerator[str, None]:
    # 1. 컨텍스트 직렬화
    # 2. 시스템 프롬프트 구성
    # 3. BedrockClient.invoke_stream() 호출
    # 4. 토큰 단위로 yield
    # 5. 인용 태그 정리 (<<CITE:...>> 제거)
    # 6. 에러 시 안내 메시지 yield
```

### 산출물
- `backend/app/pipeline/answer_generator.py`

### 검증
- RDB 데이터가 있는 질의에서 수수료율 등 수치가 정확히 인용됨
- 컨텍스트에 없는 내용이 답변에 포함되지 않음
- 스트리밍 토큰이 정상적으로 yield됨
- LLM 호출 실패 시 안내 메시지 반환

---

## Step 4-2: Stage 9 -- 환각 검증 (HallucinationValidator)

### 작업
생성된 답변이 컨텍스트 데이터에 충실한지 다계층 검증을 수행한다.

### 검증 계층

#### 1. 데이터 소스 신뢰도 (source_trust_score)
```python
def compute_source_trust(agent_results: list[AgentResult], refined: RefinedContext) -> float:
    # 답변 근거 데이터의 출처별 가중치:
    #   RDB 데이터: 1.0
    #   템플릿 기반 그래프 쿼리: 0.9
    #   검증된 동적 쿼리: 0.7
    #   미검증 동적 쿼리: 0.4
    # 가중 평균 산출
```

#### 2. 주장 커버리지 (claim_coverage)
```python
def compute_claim_coverage(answer: str, refined: RefinedContext) -> float:
    # 1. 답변에서 주요 주장(Claim) 추출 (문장 단위)
    # 2. 각 주장이 컨텍스트에서 뒷받침되는지 확인
    #    - RDB 데이터 매칭
    #    - 서브그래프 노드/엣지 매칭
    #    - 텍스트 청크 키워드 매칭
    # 3. 뒷받침되는 주장 비율 반환
```

#### 3. 수치 정합성 (numeric_accuracy)
```python
def compute_numeric_accuracy(answer: str, refined: RefinedContext) -> float:
    # 1. 답변에서 수치 추출 (정규식: 퍼센트, 금액, 비율 등)
    # 2. RDB 데이터의 수치와 비교
    #    - total_expense_ratio, nav, aum, return_* 등
    # 3. 일치율 반환
    # RDB 수치가 없으면 1.0 (패널티 없음)
```

### 최종 점수 산출
```python
def validate(answer: str, refined: RefinedContext, agent_results: list[AgentResult]) -> HallucinationResult:
    source_trust = compute_source_trust(...)
    claim_coverage = compute_claim_coverage(...)
    numeric_accuracy = compute_numeric_accuracy(...)

    # 가중 합산
    final_score = (
        source_trust * 0.3 +
        claim_coverage * 0.4 +
        numeric_accuracy * 0.3
    )

    # 등급 판정
    # >= 0.8: HIGH, >= 0.5: MEDIUM, < 0.5: LOW

    # 패스 기준: final_score >= 0.5
    # 검증 에러 시: passed=True, confidence_label="skipped"
```

### 산출물
- `backend/app/pipeline/hallucination_validator.py`

### 검증
- RDB 기반 답변이 HIGH 등급을 받음
- RDB 수치와 불일치하는 답변이 낮은 numeric_accuracy를 받음
- 검증 에러 시 "skipped"로 처리되고 답변은 정상 반환

---

## Step 4-3: 파이프라인 오케스트레이터

### 작업
Stage 0~9를 순차 실행하고 각 단계별 StageEvent(evidence 포함)를 생성하는 오케스트레이터를 구현한다.

### 실행 흐름
```python
async def run(query: str, user_id: str) -> AsyncGenerator[SSEEvent, None]:
    events = []

    # Stage 0: SecurityFilter
    #   -> blocked이면 즉시 차단 메시지 반환, 이후 단계 중단

    # Stage 1: GlossaryExpander
    #   -> ExpandedQuery 생성

    # Stage 2: EmbeddingClient
    #   -> query 벡터화

    # Stage 3: IntentClassifier
    #   -> Intent + RetrievalPlan 결정

    # Stage 4: MultiSearcher
    #   -> RetrievalPlan에 따라 필요한 소스만 검색

    # Stage 5: ResultFusioner
    #   -> RDB 우선 배치 + RRF 합산

    # Stage 6: Agent Orchestrator (Strands Agent)
    #   -> 도메인 에이전트 실행

    # Stage 7: ContextRefiner
    #   -> 컨텍스트 병합 + 정제

    # 여기까지 각 Stage 완료 시 StageEvent(evidence 포함)를 SSE로 전송

    # Stage 8: AnswerGenerator (스트리밍)
    #   -> 토큰 단위 SSE 전송

    # Stage 9: HallucinationValidator
    #   -> 검증 결과 포함한 done 이벤트 전송
```

### StageEvent 생성 (evidence 포함)
```python
# 각 Stage 실행 시:
start_time = time.monotonic()
result = await stage.process(...)
elapsed_ms = int((time.monotonic() - start_time) * 1000)

event = StageEvent(
    stage="intent_routing",
    status="done",  # done | blocked | fail
    ms=elapsed_ms,
    detail="intent=etf_fee, plan=RDB_ONLY",
    evidence={
        "intent_type": "etf_fee",
        "confidence": 0.85,
        "retrieval_plan": "RDB_ONLY",
        "entities": [...],
        "matched_keywords": ["수수료"],
        "routing_reason": "수수료/보수 관련 키워드 감지 -> RDB_ONLY",
    },
)
```

### 산출물
- `backend/app/pipeline/orchestrator.py`

### 검증
- 10개 Stage가 순차 실행됨
- Security 차단 시 Stage 0 이후 중단
- 각 StageEvent에 stage명, 상태, 소요시간, evidence dict가 포함됨

---

## Step 4-4: SSE 스트리밍 + Chat API

### 작업
파이프라인 결과를 SSE 형식으로 스트리밍하는 Chat API를 구현한다.

### Chat API 엔드포인트
```python
# POST /v1/chat
# Request Body:
{
    "messages": [{"role": "user", "content": "TIGER 미국S&P500 수수료 얼마?"}],
    "user_id": "user_001",
    "rag_mode": "hybrid"  # optional
}
# Response: SSE stream (Content-Type: text/event-stream)
```

### SSE 이벤트 형식
```
# 1. Stage 이벤트 (사전 처리 단계, evidence 포함)
data: {"type": "stage", "stage": "security", "status": "done", "ms": 5, "detail": "passed", "evidence": {...}}

data: {"type": "stage", "stage": "intent_routing", "status": "done", "ms": 120, "detail": "intent=etf_fee, plan=RDB_ONLY", "evidence": {...}}

# 2. Agent 이벤트
data: {"type": "agent", "name": "etf_agent", "tools_used": ["query_rdb", "traverse_graph"]}

# 3. 답변 토큰 스트리밍
data: {"type": "answer_chunk", "text": "TIGER "}
data: {"type": "answer_chunk", "text": "미국S&P500의 "}
data: {"type": "answer_chunk", "text": "총보수비율은 "}

# 4. 완료 이벤트 (stage_events, executed_queries 포함)
data: {"type": "done", "sources": [...], "subgraph": {...}, "validation": {...}, "data_sources_used": ["rdb"], "stage_events": [...], "executed_queries": [...]}
```

### 전달 순서
1. Stage 0~7 이벤트 (각 Stage 완료 시, evidence dict 포함)
2. Agent 이벤트 (사용된 에이전트 정보)
3. answer_chunk (토큰 단위 스트리밍)
4. Stage 8 (generate) 완료 이벤트
5. Stage 9 (verify) 완료 이벤트
6. done 이벤트 (최종 메타데이터: sources, subgraph, validation, stage_events, executed_queries)

### API 구현
```python
@router.post("/v1/chat")
async def chat(request: ChatRequest):
    query = request.messages[-1].content  # 마지막 user 메시지

    async def event_generator():
        async for event in orchestrator.run(query, request.user_id):
            yield f"data: {event.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
```

### 산출물
- `backend/app/api/chat.py`

### 검증
- `curl -N -X POST http://localhost:8000/v1/chat` 로 SSE 스트림 수신 확인
- Stage 이벤트에 evidence dict가 포함됨
- Stage 이벤트 -> Agent 이벤트 -> 답변 토큰 -> done 이벤트 순서 확인
- done 이벤트에 stage_events와 executed_queries가 포함됨
- 에러 시 안내 메시지가 SSE로 전달

---

## Phase 4 완료 기준

- [x] LLM이 RDB 데이터를 정확하게 인용한 한국어 답변을 생성한다
- [x] 답변이 토큰 단위로 스트리밍 전달된다
- [x] 환각 검증에서 RDB 기반 답변이 가장 높은 신뢰도를 받는다
- [x] RDB 수치와 답변 내 수치 불일치 시 검증 점수가 하락한다
- [x] 검증 에러 시 답변은 반환되고 검증 상태는 "skipped"이다
- [x] SSE 이벤트 순서가 정확하다: stage(+evidence) -> agent -> answer_chunk -> done(+stage_events+executed_queries)
- [x] POST /v1/chat API가 정상 동작한다
- [x] 10-Stage 오케스트레이터가 전체 파이프라인을 순차 실행한다
- [x] Security 차단 시 이후 단계가 실행되지 않는다
