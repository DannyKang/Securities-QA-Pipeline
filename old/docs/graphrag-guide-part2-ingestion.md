# Part 2: 데이터 수집 파이프라인 (Document Ingestion)

> PDF 문서를 지식 그래프로 변환하는 6단계 파이프라인의 각 기술 영역별 구현 가이드

---

## 전체 흐름

```
S3 PDF 업로드
    │
    ▼
┌──────────────────────────────────────────────────────┐
│ Phase 0. 문서 분류 (Document Classification)          │
│ 기술: Bedrock Claude Opus (멀티모달), 프롬프트 엔지니어링 │
└──────────────────────┬───────────────────────────────┘
                       ▼
┌──────────────────────────────────────────────────────┐
│ Phase 1. Markdown 변환 + 품질 검증                     │
│ 기술: Bedrock Claude Opus, 재시도 로직                  │
└──────────────────────┬───────────────────────────────┘
                       ▼
┌──────────────────────────────────────────────────────┐
│ Phase 2. 엔티티/관계 추출 (Entity Extraction)          │
│ 기술: Bedrock Claude Opus, 도메인별 추출 프롬프트        │
└──────────────────────┬───────────────────────────────┘
                       ▼
┌──────────────────────────────────────────────────────┐
│ Phase 2.5 엔티티 해소 (Entity Resolution)              │
│ 기술: 규칙 기반 매칭 + LLM 보조                        │
└──────────────────────┬───────────────────────────────┘
                       ▼
┌──────────────────────────────────────────────────────┐
│ Phase 3. Neptune 그래프 적재 (Graph Loading)           │
│ 기술: Neptune Batch API, Gremlin, IAM SigV4 서명       │
└──────────────────────┬───────────────────────────────┘
                       ▼
┌──────────────────────────────────────────────────────┐
│ Phase 4. OpenSearch 벡터 인덱싱 (Vector Indexing)      │
│ 기술: Titan 임베딩, HNSW k-NN, Nori 분석기             │
└──────────────────────────────────────────────────────┘
```

---

## Phase 0. 문서 분류 (Document Classification)

### 필요 기술
- **Amazon Bedrock** — Claude Opus 멀티모달 API 호출
- **프롬프트 엔지니어링** — PDF를 이미지로 변환 후 문서 유형 판별
- **S3 연동** — boto3를 통한 문서 읽기

### 구현 가이드

**핵심 소스:** `backend-app/app/pipeline/document_classifier.py`

**문서 유형 (DocumentType enum):**
| 유형 | 설명 | 온톨로지 네임스페이스 |
|------|------|---------------------|
| `fund_prospectus` | 펀드 투자설명서 | FUND_ |
| `fund_marketing` | 펀드 마케팅 자료 | FUND_ |
| `credit_report` | 기업 신용평가 보고서 | CORP_ |
| `macro_weekly` | 매크로 주간 리포트 | MACRO_ |

**분류 프로세스:**
1. S3에서 PDF 다운로드
2. PDF 첫 수 페이지를 이미지로 변환 (멀티모달 입력)
3. Bedrock Claude Opus에 이미지 + 분류 프롬프트 전송
4. JSON 응답 파싱 → `ClassificationResult` (type, confidence, metadata)
5. `confidence_threshold` (기본 0.7) 미만이면 재시도 또는 실패 처리

**기술 포인트:**
- 멀티모달 LLM을 활용하면 표/차트가 포함된 PDF도 정확히 분류 가능
- 분류 결과를 S3에 `classification.json`으로 체크포인트 저장 → 재처리 시 스킵

```python
# 분류 프롬프트 구조 (개념)
prompt = """다음 문서의 유형을 분류하세요.
가능한 유형: fund_prospectus, credit_report, macro_weekly, fund_marketing
JSON 형식으로 응답: {"document_type": "...", "confidence": 0.0~1.0, "reasoning": "..."}"""
```

---

## Phase 1. Markdown 변환 + 품질 검증

### 필요 기술
- **Bedrock Claude Opus** — PDF 내용을 구조화된 Markdown으로 변환
- **품질 검증 로직** — 변환 결과의 완전성 검사

### 구현 가이드

**핵심 소스:** `backend-app/app/pipeline/pipeline_orchestrator.py`

**변환 프로세스:**
1. PDF 전체 페이지를 LLM에 전달
2. 표, 리스트, 섹션 구조를 보존한 Markdown으로 변환
3. **품질 검증 (Phase 1.5):** 원본 대비 정보 누락, 구조 왜곡 검사
4. 품질 미달 시 재시도 (최대 3회)

**기술 포인트:**
- 증권 문서는 복잡한 표(수수료율, 재무지표)가 많으므로 표 구조 보존이 핵심
- 품질 검증은 `QualityReport` 모델로 구조화된 피드백 제공
- 체크포인트: 변환 결과를 S3에 저장하여 이후 단계에서 재사용

---

## Phase 2. 엔티티/관계 추출 (Entity Extraction)

### 필요 기술
- **Bedrock Claude Opus** — 구조화된 추출 프롬프트
- **도메인 온톨로지 스키마** — 노드 타입, 엣지 타입 정의
- **JSON 파싱** — LLM 출력의 구조화된 파싱

### 구현 가이드

**핵심 소스:** `backend-app/app/pipeline/pipeline_orchestrator.py`

**온톨로지 노드 타입 (23종):**

| 도메인 | 노드 타입 | 설명 |
|--------|----------|------|
| FUND | Product, Class, Fee, Risk, Benchmark, Strategy, Holding, Performance, Manager, Classification, RiskFactor, CostProjection, HedgePolicy, ProductFamily | 펀드 관련 14종 |
| CORP | Company, Industry, CreditRating, CreditChange, FinancialMetric, Subsidiary, OperationalMetric | 기업 관련 7종 |
| MACRO | Indicator, Trend, Event, CreditSpread, Sector, RatingChange, WeeklyReport, Strategy, InvestorFlow | 매크로 관련 9종 (일부 공유) |

**추출 프로세스:**
1. 문서 유형에 따라 **도메인별 추출 프롬프트** 선택
2. Markdown 내용 + 스키마 정의를 LLM에 전달
3. LLM이 노드/엣지를 JSON으로 출력
4. `ExtractionResult` 모델로 파싱 및 검증
5. 결과를 `extraction.json`으로 S3에 체크포인트 저장

**추출 프롬프트 설계 핵심:**
```
[도메인 스키마 정의]
- 노드 타입별 필수/선택 속성 명세
- 엣지 타입별 source → target 관계 명세

[추출 규칙]
- 동일 엔티티는 하나의 노드로 통합
- 수치 데이터는 단위 포함하여 추출
- 관계의 방향성 명확히 지정

[출력 형식]
{"nodes": [...], "edges": [...]}
```

**기술 포인트:**
- 도메인별 프롬프트 분리로 추출 정확도 향상
- 노드 ID 생성 규칙: `{DOMAIN}_{Type}_{name_hash}` (예: `FUND_Product_abc123`)

---

## Phase 2.5 엔티티 해소 (Entity Resolution)

### 필요 기술
- **문자열 유사도 매칭** — 동일 엔티티의 다른 표기 통합
- **교차 문서 연결** — 서로 다른 문서에서 추출된 같은 엔티티 연결
- **master_node_id 체계** — 대표 노드 기반 중복 제거

### 구현 가이드

**핵심 소스:** `backend-app/app/pipeline/pipeline_orchestrator.py`

**해소 프로세스:**
1. 추출된 전체 노드를 타입별로 그룹화
2. 같은 타입 내에서 이름/속성 기반 유사도 비교
3. 유사도 임계값 이상이면 동일 엔티티로 판정
4. 대표 노드(`master_node_id`) 지정, 나머지는 대표 노드로 연결
5. `resolution.json`으로 S3에 체크포인트 저장

**기술 포인트:**
- `master_node_id`는 QA 파이프라인의 진입점 해석(EntryResolver)에서도 활용
- 교차 도메인 연결: 예) 펀드가 투자한 기업 → FUND_Holding ↔ CORP_Company

---

## Phase 3. Neptune 그래프 적재 (Graph Loading)

### 필요 기술
- **Amazon Neptune** — Gremlin 쿼리 언어
- **IAM SigV4 서명** — Neptune HTTP 엔드포인트 인증
- **배치 API** — 대량 노드/엣지 일괄 적재
- **GraphSON v3** — Neptune 응답 형식 파싱

### 구현 가이드

**핵심 소스:**
- `backend-app/app/clients/neptune_client.py` — Neptune 클라이언트
- `backend-app/app/pipeline/pipeline_orchestrator.py` — 적재 로직

**Neptune 클라이언트 구현:**
```python
# 핵심 구조 (neptune_client.py 요약)
class NeptuneClient:
    endpoint: str       # Neptune HTTP 엔드포인트 (포트 8182)

    async def execute(self, gremlin_query: str) -> list:
        """IAM SigV4 서명 후 HTTP POST로 Gremlin 쿼리 실행"""
        # 1. boto3 credentials로 SigV4 서명 생성
        # 2. requests.post(endpoint, json={"gremlin": query})
        # 3. GraphSON v3 응답 언래핑 (_unwrap_graphson)

    def _unwrap_graphson(self, data) -> any:
        """g:List, g:Map, g:Path, g:T 등 GraphSON 타입 변환"""
```

**배치 적재 전략:**
- 최대 50개 노드/배치, 1MB 크기 제한
- 노드 생성: `g.addV(label).property(id, ...).property(key, val)`
- 엣지 생성: `g.V(src).addE(label).to(g.V(tgt)).property(key, val)`
- 배치 단위로 트랜잭션 처리

**GraphSON v3 언래핑:**
Neptune은 `{"@type": "g:List", "@value": [...]}` 형태로 응답하므로,
재귀적으로 순수 Python 객체로 변환하는 `_unwrap_graphson` 함수가 필수입니다.

---

## Phase 4. OpenSearch 벡터 인덱싱

### 필요 기술
- **Amazon OpenSearch Serverless (AOSS)** — 벡터 + 키워드 인덱스
- **Amazon Bedrock Titan Text Embeddings v2** — 1024차원 벡터 생성
- **HNSW 알고리즘** — 근사 최근접 이웃 검색
- **Nori 분석기** — 한국어 형태소 분석

### 구현 가이드

**핵심 소스:** `backend-app/app/clients/opensearch_client.py`

**인덱스 매핑 설계:**
```json
{
  "settings": {
    "index.knn": true,
    "analysis": {
      "analyzer": {
        "nori_analyzer": {
          "type": "custom",
          "tokenizer": "nori_tokenizer"
        }
      },
      "tokenizer": {
        "nori_tokenizer": {
          "type": "nori_tokenizer",
          "decompound_mode": "mixed"
        }
      }
    }
  },
  "mappings": {
    "properties": {
      "entity_id":      { "type": "keyword" },
      "node_type":      { "type": "keyword" },
      "node_label":     { "type": "text", "analyzer": "nori_analyzer" },
      "text_content":   { "type": "text", "analyzer": "nori_analyzer" },
      "document_id":    { "type": "keyword" },
      "master_node_id": { "type": "keyword" },
      "embedding": {
        "type": "knn_vector",
        "dimension": 1024,
        "method": {
          "name": "hnsw",
          "engine": "faiss",
          "space_type": "l2",
          "parameters": { "ef_construction": 256, "m": 16 }
        }
      }
    }
  }
}
```

**인덱싱 프로세스:**
1. 각 노드의 텍스트 속성 결합 → `text_content` 생성
2. `text_content`를 Titan 임베딩 모델에 전달 → 1024차원 벡터
3. OpenSearch bulk API로 일괄 인덱싱
4. 임베딩 캐시 (LRU, 기본 256개)로 중복 임베딩 방지

**Nori 분석기 설정 포인트:**
- `decompound_mode: mixed` — 복합명사를 원형+분해형 모두 인덱싱
- 한국어 증권 용어 검색 정확도에 핵심적 역할

---

## 체크포인트/리플레이 패턴

### 필요 기술
- **S3 기반 중간 결과 저장** — 각 Phase 완료 시 JSON 저장
- **상태 머신** — PipelineStatus enum으로 진행 상태 추적

### 상태 흐름
```
PENDING → CLASSIFYING → CONVERTING → EXTRACTING → RESOLVING → LOADING → INDEXING → COMPLETED
                                                                                  ↘ FAILED
```

### 체크포인트 파일
| Phase | 체크포인트 파일 | 내용 |
|-------|---------------|------|
| 0 | `classification.json` | 문서 유형, 신뢰도 |
| 2 | `extraction.json` | 추출된 노드/엣지 |
| 2.5 | `resolution.json` | 엔티티 해소 매핑 |

**재처리 로직:**
- `force_reprocess=False` (기본): 체크포인트 존재 시 해당 Phase 스킵
- `force_reprocess=True`: 전체 재처리

이 패턴으로 대량 문서 처리 중 실패해도 마지막 성공 지점부터 재개할 수 있습니다.
