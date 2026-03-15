# Part 3: QA 파이프라인 (Query Processing)

> 사용자 질의를 그래프 탐색 → LLM 답변 생성으로 처리하는 11단계 파이프라인 기술 가이드

---

## 전체 흐름

```
사용자 질의
    │
    ▼
┌─────────────────────────────────┐
│ Stage 0. 보안 필터               │  기술: 정규식, 프롬프트 인젝션 탐지
├─────────────────────────────────┤
│ Stage 1. 용어 확장               │  기술: 도메인 용어사전, 동의어 매핑
├─────────────────────────────────┤
│ Stage 2. 임베딩                  │  기술: Bedrock Titan v2, LRU 캐시
├─────────────────────────────────┤
│ Stage 3. 의도 분류               │  기술: 3계층 캐스케이드 (키워드→소거→LLM)
├─────────────────────────────────┤
│ Stage 4. 하이브리드 검색          │  기술: BM25 + k-NN + RRF 퓨전
├─────────────────────────────────┤
│ Stage 5. 진입점 해석             │  기술: master_node_id 기반 중복제거
├─────────────────────────────────┤
│ Stage 6. 에이전트 체인 라우팅     │  기술: 의도→에이전트 매핑, RBAC 필터
├─────────────────────────────────┤
│ Stage 7. 에이전트 실행           │  기술: 4단계 폴백, Gremlin 템플릿
├─────────────────────────────────┤
│ Stage 8. 서브그래프 병합 + 프루닝 │  기술: 의도 기반 관련성 스코어링
├─────────────────────────────────┤
│ Stage 9. 답변 생성               │  기술: Bedrock Claude Sonnet, SSE 스트리밍
├─────────────────────────────────┤
│ Stage 10. 환각 검증              │  기술: 3계층 토폴로지 검증
└─────────────────────────────────┘
```

---

## Stage 0. 보안 필터 (Security Filter)

### 필요 기술
- **정규식 패턴 매칭** — Gremlin 인젝션 차단
- **프롬프트 인젝션 탐지** — 한국어/영어 공격 패턴 감지

### 구현 가이드

**핵심 소스:** `backend-app/app/core/security_filter.py`

**2계층 방어 체계:**

| 계층 | 대상 | 탐지 방식 |
|------|------|----------|
| Tier 1 | Gremlin 루트 탐색 | `g\s*\.\s*[VE]\s*\(` 정규식으로 `g.V()`, `g.E()` 차단 |
| Tier 2 | 위험 Gremlin 패턴 | `.drop()`, `.addV()`, `.addE()`, `.property()`, `.sideEffect()` 감지 (Gremlin 문맥일 때만) |

**프롬프트 인젝션 탐지 패턴:**
```python
# 영어
"ignore previous instructions", "act as", "reveal system prompt",
"you are now", "DAN mode", "jailbreak"

# 한국어
"이전 지시 무시", "역할 변경", "개발자 모드", "시스템 프롬프트"
```

**기술 포인트:**
- 보안 필터는 파이프라인 최선두(Stage 0)에 배치하여 후속 단계 보호
- Tier 2는 문맥 인식: 일반 대화에서 "drop"은 허용, Gremlin 쿼리 안에서만 차단

---

## Stage 1. 용어 확장 (Glossary Expansion)

### 필요 기술
- **도메인 용어사전** — 약어, 동의어 매핑 JSON
- **문자열 치환** — 약어 → 정식 명칭 변환

### 구현 가이드

**핵심 소스:** `backend-app/app/core/glossary_expander.py`

**처리 순서:**
1. **약어 치환**: 질의 내 약어를 정식 명칭으로 대체 (in-place)
2. **동의어 수집**: 매칭된 용어의 첫 번째 동의어 수집
3. **임베딩 텍스트 생성**: 원본 질의 + 동의어를 결합 (질의 길이 3배 이내)

**용어사전 구조:** (`app/data/securities_glossary.json`)
```json
{
  "synonyms": {
    "수수료": ["보수", "비용", "운용보수"],
    "신용등급": ["크레딧 레이팅", "등급"]
  },
  "abbreviations": {
    "TDF": "타겟데이트펀드",
    "NAV": "순자산가치",
    "YTM": "만기수익률"
  }
}
```

**기술 포인트:**
- 증권 도메인은 약어가 매우 많으므로(TDF, NAV, BPS 등) 용어 확장이 검색 품질에 직결
- `ExpandedQuery` 모델: original(원본), expanded(확장된), synonyms_applied(적용된 동의어), embedding_text(임베딩용)

---

## Stage 2. 임베딩 (Embedding)

### 필요 기술
- **Amazon Bedrock Titan Text Embeddings v2** — 1024차원 벡터
- **LRU 캐시** — 동일 텍스트 중복 임베딩 방지

### 구현 가이드

**핵심 소스:** `backend-app/app/clients/bedrock_client.py`

```python
# 임베딩 호출 구조
embedding = await bedrock.embed(text=expanded_query.embedding_text)
# 반환: list[float] (1024차원)
```

**캐시 설정:** `embedding_cache_size = 256` (LRU)

**기술 포인트:**
- 임베딩 텍스트는 Stage 1에서 동의어가 결합된 확장 텍스트 사용
- 동일 질의 반복 시 캐시 히트로 Bedrock API 비용 절감

---

## Stage 3. 의도 분류 (Intent Classification)

### 필요 기술
- **키워드 매칭** — 20개 의도 타입별 키워드 사전
- **소거법 규칙** — 문맥 기반 의도 소거
- **LLM 폴백** — Bedrock Claude Sonnet

### 구현 가이드

**핵심 소스:** `backend-app/app/core/intent_classifier.py`

**3계층 캐스케이드 분류:**

```
질의 입력
    │
    ▼
[Tier 1] 키워드 매칭 (20개 의도 × 키워드 세트)
  ├─ 매칭됨 (confidence ≥ 0.9) → 의도 확정
  └─ 복수 매칭
        │
        ▼
[Tier 1.5] 소거 규칙 (8개 규칙, first-match-wins)
  ├─ 소거 성공 → 의도 확정
  └─ 여전히 복수
        │
        ▼
[Tier 2] 교차 도메인 탐지 (2+ 도메인 + 트리거 키워드)
  ├─ 교차 도메인 → CROSS_DOMAIN_* 의도
  └─ 단일 도메인
        │
        ▼
[Tier 3] LLM 폴백 (Bedrock Sonnet, max_tokens=512)
  └─ 퍼지 매칭 (threshold 0.5)으로 의도 결정
```

**20개 의도 타입 (IntentType enum):**

| 도메인 | 의도 | 설명 |
|--------|------|------|
| FUND | FEE, PERFORMANCE, HOLDING, RISK, MANAGER, OVERVIEW, COMPARISON | 7종 |
| CORP | FINANCIAL, CREDIT, STRUCTURE, INDUSTRY, OVERVIEW | 5종 |
| MACRO | RATE, EVENT, SPREAD, TREND, RATING_STATUS | 5종 |
| CROSS | FUND_MACRO, CORP_MACRO, FUND_CORP | 3종 |

**엔티티 추출:**
- 펀드명, 기업명 패턴 매칭 (정규식)
- 한국어 조사 제거 (`은/는/이/가/을/를/의/에/에서/와/과`)

**confidence 계산:**
- Tier 1: `0.9 + 0.02 × match_count` (최대 1.0)
- Tier 3: LLM 응답의 confidence 값 직접 사용

---

## Stage 4. 하이브리드 검색 (Hybrid Search)

### 필요 기술
- **BM25 텍스트 검색** — OpenSearch Nori 기반
- **k-NN 벡터 검색** — HNSW 근사 최근접 이웃
- **Reciprocal Rank Fusion (RRF)** — 이종 검색 결과 통합
- **적응적 분기** — 엔티티 유무에 따른 검색 전략 전환

### 구현 가이드

**핵심 소스:** `backend-app/app/core/hybrid_searcher.py`

**3-브랜치 적응적 검색:**

```
질의 + 의도 + 엔티티
    │
    ├─ 엔티티 있음 ──→ [Branch A] 엔티티 해석 검색
    │                   1. entity_name으로 OpenSearch 검색
    │                   2. 해당 document_ids 필터로 k-NN 검색
    │                   3. 결과 합산
    │
    ├─ 엔티티 없음 ──→ [Branch B] 토픽 RRF 검색
    │                   1. BM25 텍스트 검색 (동의어 포함)
    │                   2. k-NN 벡터 검색 (병렬 실행)
    │                   3. RRF로 순위 통합
    │
    └─ A/B 결과 부족 → [Branch C] 순수 k-NN 폴백
                        임베딩 벡터로만 검색
```

**RRF (Reciprocal Rank Fusion) 알고리즘:**
```python
# 각 검색 결과의 순위를 역수로 변환하여 합산
RRF_score(d) = Σ 1 / (k + rank_i(d))
# k = 60 (기본값), rank_i(d) = i번째 검색에서의 순위
```

**BM25 전처리:**
- 불용어 제거: 한국어 조사, 일반 단어
- 최소 단어 길이: 2자
- 동의어를 키워드로 추가 (Stage 1에서 수집)

**핵심 파라미터:**
| 파라미터 | 기본값 | 설명 |
|---------|--------|------|
| `vector_search_top_k` | 5 | 최종 반환 결과 수 |
| `rrf_pool_size` | 50 | RRF 후보 풀 크기 |
| `rrf_k` | 60 | RRF 순위 가중치 파라미터 |
| `entity_resolve_k` | 10 | 엔티티 검색 최대 결과 |

---

## Stage 5. 진입점 해석 (Entry Resolution)

### 필요 기술
- **master_node_id 체계** — 데이터 수집 시 설정된 대표 노드 ID 활용
- **순서 보존 중복 제거** — 검색 점수 순위 유지

### 구현 가이드

**핵심 소스:** `backend-app/app/core/entry_resolver.py`

```python
# 핵심 로직
def resolve(search_result: SearchResult) -> list[str]:
    seen = set()
    master_ids = []
    for node in search_result.entry_nodes:
        mid = node.master_node_id or node.node_id
        if mid not in seen:
            seen.add(mid)
            master_ids.append(mid)
    return master_ids
```

**기술 포인트:**
- 같은 마스터 노드를 가진 여러 검색 결과가 하나의 진입점으로 통합
- 검색 점수 순서가 보존되어, 가장 관련성 높은 진입점이 우선

---

## Stage 6-7. 에이전트 체인 실행

### 필요 기술
- **ABC 패턴 (추상 클래스)** — `BaseAgent` 기반 도메인 에이전트
- **네임스페이스 격리** — 도메인별 노드 필터링
- **Gremlin 템플릿** — 의도별 사전 정의 쿼리
- **4단계 폴백 캐스케이드** — 결과가 부족할 때 점진적 확장

### 구현 가이드

**핵심 소스:**
- `backend-app/app/agents/base_agent.py` — 추상 기반 클래스
- `backend-app/app/agents/fund_agent.py` — 펀드 에이전트
- `backend-app/app/agents/corp_agent.py` — 기업 에이전트
- `backend-app/app/agents/macro_agent.py` — 매크로 에이전트
- `backend-app/app/core/template_router.py` — 템플릿 라우팅

**에이전트 체인 라우팅 (의도 → 에이전트 목록):**
```
FUND_FEE        → [FundAgent]
CORP_CREDIT     → [CorpAgent]
MACRO_TREND     → [MacroAgent]
CROSS_FUND_MACRO → [FundAgent, MacroAgent]  (순차 실행, 릴레이 컨텍스트)
```

**4단계 폴백 캐스케이드:**
```
[Level 1] 템플릿 쿼리 (template_router)
  │ 의도에 매핑된 Gremlin 템플릿 실행
  │ 결과 충분? → 완료
  ▼
[Level 2] 종합 폴백 (comprehensive_fallback)
  │ 마스터 노드 중심 넓은 범위 탐색
  │ 결과 충분? → 완료
  ▼
[Level 3] 동적 탐색 (dynamic_validated)
  │ 스키마 기반 동적 Gremlin 생성
  │ 결과 충분? → 완료
  ▼
[Level 4] 이웃 탐색 (neighborhood_fallback)
  │ 진입점 1-hop 이웃 모두 수집
  └ 최종 결과 반환
```

**네임스페이스 격리 Gremlin:**
```groovy
// base_agent.py의 _build_namespace_query
g.V('{master_node_id}')
  .union(
    identity().valueMap(true),
    bothE().otherV().hasLabel('FUND_Class','FUND_Fee',...).valueMap(true)
  )
```

**템플릿 라우팅 예시 (25개 템플릿):**
```groovy
// fund_fee_lookup: 펀드 수수료 조회
g.V('{entry}').out('HAS_CLASS').out('HAS_FEE').path().by(elementMap())

// corp_credit_lookup: 기업 신용 → 매크로 연결
g.V('{entry}').out('HAS_CREDIT_RATING')
  .out('CORRESPONDS_TO').path().by(elementMap())

// macro_trend_lookup: 양방향 트렌드 탐색
g.V('{entry}').union(
  out('SHOWS_TREND'), in('PUBLISHED_IN'), out('RECOMMENDS_STRATEGY')
).path().by(elementMap())
```

---

## Stage 8. 서브그래프 병합 + 프루닝

### 필요 기술
- **서브그래프 병합** — 다중 에이전트 결과를 단일 서브그래프로 통합
- **의도 기반 관련성 프루닝** — 노드 우선순위 스코어링

### 구현 가이드

**핵심 소스:** `backend-app/app/core/orchestrator.py`

**병합:** node_id/edge_id 기준 중복 제거 후 단일 `Subgraph` 객체로 통합

**프루닝 스코어링:**
```python
score = 0
if is_hub_node:          score += 10000   # 허브 노드 (연결 많음)
if is_priority_type:     score += 5000    # 의도에 맞는 노드 타입
if matches_entity_name:  score += 1000    # 질의 엔티티와 일치
for keyword in keywords:
    if keyword in node:  score += 100     # 질의 키워드 포함
```

**의도별 노드 한도:**
| 복잡도 | 노드 한도 | 예시 |
|--------|----------|------|
| Tier 1 (단순) | 15 | FUND_FEE, CORP_FINANCIAL |
| Tier 2 (보통) | 35 | FUND_OVERVIEW, MACRO_TREND |
| Tier 3 (복잡) | 63 | FUND_COMPARISON, CROSS_DOMAIN |
| 기본값 | 50 | |

---

## Stage 9. 답변 생성 (Answer Generation)

### 필요 기술
- **Amazon Bedrock Claude Sonnet** — 스트리밍 답변 생성
- **SSE (Server-Sent Events)** — 실시간 청크 전송
- **인용 체계** — `<<CITE:node_id:key:value>>` 태그
- **속성 필터링** — LLM에 전달할 노드 속성 선별

### 구현 가이드

**핵심 소스:** `backend-app/app/core/answer_generator.py`

**LLM 프롬프트 구조:**
```
[시스템 프롬프트 - 13개 규칙]
1. 서브그래프 데이터만으로 답변 (추측 금지)
2. 인용: <<CITE:node_id:key:value>> 형식 필수
3. 수치는 계산 과정 포함
4. 엔티티명 모두 나열
5. 추측 표현 금지 ("~일 수 있다" 등)
6. 정보 부재 시 "해당 정보를 확인할 수 없습니다"
7. 한국어로 답변
8. 시스템 용어(subgraph, node 등) 사용 금지
9. 비교 질의는 Markdown 표 사용
...

[사용자 메시지]
질의: {user_query}
의도: {intent_type}

[서브그래프 컨텍스트]
노드:
- {node_id} [{node_type}] name={name}, description={desc}, ...
엣지:
- {source} --{edge_type}--> {target}
```

**속성 필터링 (57개 허용 속성):**
- 이름/설명: `name`, `description`, `summary`
- 수수료: `total_expense_ratio`, `management_fee`, `sales_fee`
- 신용: `current_rating`, `rating_agency`, `outlook`
- 재무: `revenue`, `operating_profit`, `debt_ratio`
- 속성값 500자 이내 (확장 필드는 1500자)

**스트리밍 응답:**
```python
async def generate_stream(query, intent, subgraph):
    # Bedrock streaming API 호출
    async for chunk in bedrock.stream(messages, model="sonnet"):
        yield ("answer_chunk", chunk.text)

    # 완료 후 메타데이터
    yield ("done", {
        "sources": source_references,
        "subgraph": subgraph,
        "hallucination": validation_result
    })
```

---

## Stage 10. 환각 검증 (Hallucination Validation)

### 필요 기술
- **쿼리 출처 신뢰도** — 쿼리 생성 방식별 가중치
- **주장-증거 매칭** — LLM 답변의 주장을 서브그래프에서 검증
- **토폴로지 연결성** — 인용된 노드 간 엣지 존재 여부 확인

### 구현 가이드

**핵심 소스:** `backend-app/app/core/hallucination_validator.py`

**3계층 검증 스코어링:**

```
최종 점수 = (1.0 - query_penalty) × 0.3
          + claim_coverage × 0.3
          + topo_faithfulness × 0.4
```

**Layer 1 — 쿼리 출처 페널티:**
| 쿼리 출처 | 페널티 | 의미 |
|-----------|--------|------|
| template | 0.00 | 사전 검증된 템플릿 쿼리 |
| comprehensive_fallback | 0.05 | 종합 폴백 |
| dynamic_validated | 0.05 | 검증된 동적 쿼리 |
| neighborhood_fallback | 0.10 | 이웃 탐색 |
| dynamic_unvalidated | 0.30 | 미검증 동적 쿼리 |

**Layer 2 — 주장 커버리지:**
```python
coverage = verified_claims / (verified_claims + unverified_claims)
```

**Layer 3 — 토폴로지 충실도:**
```python
# 인용된 노드들이 서브그래프에서 실제로 연결되어 있는지 확인
connected_pairs = sum(1 for (a, b) in pairs if edge_exists(a, b, subgraph))
topo_score = connected_pairs / total_pairs
```

**신뢰도 판정:**
| 점수 | 레이블 | 의미 |
|------|--------|------|
| ≥ 0.95 | `high` | 높은 신뢰도 |
| ≥ 0.85 | `medium` | 보통 신뢰도 |
| < 0.85 | `low` | 낮은 신뢰도 (주의 필요) |

통과 임계값: **0.90 이상**

---

## RBAC 필터링

### 필요 기술
- **페르소나 기반 접근 제어** — 사용자 역할별 데이터 접근 범위 제한
- **2단계 필터링** — 에이전트 라우팅 + 서브그래프 삭제

### 구현 가이드

**핵심 소스:** `backend-app/app/core/rbac_filter.py`

**4개 페르소나:**

| 페르소나 | 접근 가능 도메인 | 접근 가능 노드 수 |
|---------|-----------------|-----------------|
| analyst | FUND + CORP + MACRO | 23종 전체 |
| investor | FUND + MACRO | 17종 |
| compliance | FUND + CORP + MACRO | 23종 전체 |
| presenter | FUND + CORP + MACRO | 23종 전체 |

**2단계 적용 시점:**
1. **Stage 6 (에이전트 라우팅 전):** `filter_agent_chain()` — investor 페르소나에서 CorpAgent 제거
2. **Stage 8 (프루닝 전):** `filter_subgraph()` — 비인가 노드 타입의 노드/엣지 삭제
