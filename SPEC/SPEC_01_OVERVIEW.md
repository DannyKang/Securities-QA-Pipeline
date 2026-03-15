# QA Pipeline 요구사항 SPEC - 01. 시스템 개요

## 1. 시스템 목적

증권사의 상품 정보(ETF 투자설명서, 펀드 투자설명서, 채권 신용평가 보고서 등)를 Knowledge Graph로 구조화한 시스템이 있다. Data Pipeline 팀이 **AWS GraphRAG Toolkit**을 활용하여 원본 문서로부터 **Lexical Graph**를 구축했으며, 이 그래프에는 원본 문서(Source) -> 청크(Chunk) -> 추출 엔티티/토픽이 연결되어 있다.

이 SPEC은 해당 Lexical Graph와 상품 마스터 RDB를 기반으로 사용자의 자연어 질의에 정확한 답변을 생성하는 **QA Pipeline(Retrieval -> 답변 생성)** 과 이를 위한 **Frontend/Backend**를 다룬다.

---

## 2. 시스템 아키텍처

### 2.1 전체 구성

시스템은 크게 3개 레이어로 구성된다.

- **Frontend**: 사용자가 질문을 입력하고, 답변과 그래프 시각화를 확인하는 웹 UI
- **Backend**: 질의를 받아 다단계 QA Pipeline을 실행하고, 스트리밍으로 답변을 반환하는 API 서버
- **Data Store**: 4종류의 데이터 저장소를 사용한다
  - **RDB (Aurora PostgreSQL)**: 상품 마스터 데이터 (Source of Truth)
  - **Graph DB (Neptune)**: AWS GraphRAG Toolkit이 생성한 Lexical Graph
  - **Vector DB (OpenSearch)**: 청크 임베딩 기반 벡터 검색
  - **LLM (Bedrock)**: 의도 분류, 답변 생성, 임베딩

### 2.2 데이터 계층 우선순위

질의 응답 시 데이터 소스 간 **우선순위**가 존재한다.

1. **RDB (Source of Truth)**: 상품명, 기준가격, 수수료율, 설정일, 운용사 등 정형 마스터 데이터는 RDB가 최우선이다. RDB 데이터가 있으면 그래프/벡터 검색 결과보다 우선한다.
2. **Graph DB**: 문서에서 추출된 구조적 관계, 엔티티 간 연결, 문맥 정보를 제공한다.
3. **Vector DB**: 비정형 텍스트에 대한 의미적 유사도 검색을 제공한다.

### 2.3 통신 방식

- Frontend -> Backend: REST API 호출, 답변은 SSE(Server-Sent Events) 스트리밍으로 수신
- Backend -> Data Store: 각 저장소별 SDK/API 호출 (SQL, OpenCypher, OpenSearch, Bedrock 등)

### 2.4 기술 스택

| 레이어 | 기술 | 비고 |
|--------|------|------|
| Frontend | Next.js (App Router), React, TypeScript | 직접 SSE 파싱으로 실시간 스트리밍 처리 |
| Frontend 시각화 | Cytoscape.js (react-cytoscapejs) | 그래프 시각화 (fcose 레이아웃) |
| Backend | FastAPI, Python 3.10+ | Pydantic v2로 데이터 모델링, Python 3.11 런타임 |
| Backend Agent | AWS Strands Agents SDK (strands-agents >= 1.0) | LLM 기반 자율 도구 선택, @tool 데코레이터 |
| RDB | Amazon Aurora PostgreSQL | 상품 마스터 데이터 (Source of Truth) |
| Graph DB | Amazon Neptune (OpenCypher) | Lexical Graph 저장/탐색 |
| Vector DB | Amazon OpenSearch Serverless | 한국어 형태소 분석(Nori) + kNN 벡터 검색 |
| GraphRAG Build | AWS GraphRAG Toolkit | Lexical Graph 구축 (Data Pipeline 팀) |
| LLM | Amazon Bedrock (Claude, Titan Embed) | 의도 분류(LLM 폴백), 에이전트 도구 선택, 답변 생성, 임베딩. 역할별 모델 분리 설정 가능 |
| Infra | AWS CDK, EKS, ALB | 컨테이너 기반 배포 |

---

## 3. 도메인 모델

### 3.1 Lexical Graph 구조 (AWS GraphRAG Toolkit)

Data Pipeline 팀이 AWS GraphRAG Toolkit으로 구축한 Lexical Graph는 다음 계층 구조를 갖는다.

```
Source (원본 문서)
  └── Chunk (텍스트 청크, 임베딩 벡터 포함)
        └── Entity / Topic (추출된 엔티티, 토픽)
              └── Entity 간 Relationship
```

- **Source 노드**: 원본 문서 메타데이터 (문서 유형, 발행일, 상품코드 등)
- **Chunk 노드**: 문서를 분할한 텍스트 조각. 임베딩 벡터가 포함되어 벡터 검색의 대상이 된다
- **Entity 노드**: 청크에서 추출된 명명 엔티티 (상품명, 기업명, 지표명, 인물명 등)
- **Topic 노드**: 청크에서 추출된 주제/개념 (금리 전망, 신용리스크, 운용전략 등)

QA Pipeline의 Retrieval은 이 Lexical Graph 구조에 맞게 설계되어야 한다.

### 3.2 상품 도메인 구분

상품은 3개 도메인으로 구분된다.

| 도메인 | 설명 | 예시 데이터 |
|--------|------|------------|
| ETF | 상장지수펀드 상품 | TIGER 차이나전기차 ETF, KODEX 200 등 |
| 펀드 | 일반 공모/사모 펀드 상품 | 인디아인프라펀드, 글로벌채권펀드 등 |
| 채권 | 채권 및 신용평가 관련 | 기업 신용등급, 발행조건, 크레딧 리서치 등 |

### 3.3 RDB 마스터 데이터

RDB에는 상품의 정형 마스터 데이터가 저장된다. 이 데이터는 **Source of Truth**로서 다른 소스의 데이터보다 우선한다.

RDB에 포함되는 주요 데이터:
- 상품 기본 정보 (상품코드, 상품명, 상품유형, 설정일, 운용사 등)
- 수수료/보수 정보 (판매수수료, 운용보수, 총보수 등)
- 수익률 정보 (1개월, 3개월, 6개월, 1년, 설정 이후 수익률 등)
- 기준가/NAV 정보
- 벤치마크 정보
- 리스크 등급

---

## 4. 사용자 역할

시스템은 사용자 역할에 따라 접근 가능한 데이터 범위가 달라질 수 있다. 구체적인 역할 정의와 접근 범위는 추후 정의한다.

---

## 5. 질의 의도 (Intent) 분류 체계

사용자 질의는 의도(Intent)로 분류되며, 의도에 따라 **어떤 데이터 소스를 조회할지**가 결정된다.

### 5.1 의도 유형 예시

**상품 정보 조회** (주로 RDB):
- 수수료/보수 조회, 수익률 조회, 기준가 조회, 상품 기본정보, 상품 비교

**문서 기반 분석** (주로 Graph + Vector):
- 운용전략 분석, 리스크 요인 분석, 투자설명서 내용 질의, 신용평가 의견

**복합 질의** (RDB + Graph + Vector):
- "이 펀드의 수수료는 얼마이고, 투자설명서에서 말하는 주요 리스크는?"

**크로스 도메인 질의**:
- ETF와 펀드 비교, 채권 발행 기업의 펀드 보유 여부 등

### 5.2 의도-데이터소스 매핑 (핵심 요구사항)

의도 분류 결과에 따라 어떤 데이터 소스를 조합하여 검색할지가 결정된다.

| 검색 전략 | 설명 | 사용 시점 |
|-----------|------|----------|
| RDB Only | SQL로 정형 데이터만 조회 | 수수료, 수익률, 기준가 등 단순 팩트 질의 |
| Keyword Search | OpenSearch BM25 텍스트 검색 | 특정 용어/엔티티가 명확한 질의 |
| Vector Search | OpenSearch kNN 벡터 검색 | 의미적 유사도 기반 탐색 |
| Graph Traversal | Neptune OpenCypher 그래프 탐색 | 관계/구조 기반 질의 (연결된 엔티티, 문서 계층) |
| Hybrid + Rerank | 복수 소스 결과를 합산/재순위화 | 복합 질의, 분석형 질의 |

---

## 6. 평가 시나리오 개요

시스템의 정확도를 검증하기 위한 평가 시나리오가 정의된다.

- 도메인별(ETF, 펀드, 채권) 시나리오
- 난이도 3단계: Basic, Intermediate, Advanced
- 각 시나리오에는 기대 의도, 기대 데이터 소스, 기대 답변 내용이 명시된다
- 특히 **RDB 데이터와 그래프 데이터가 충돌할 때 RDB가 우선하는지** 검증하는 시나리오 포함
- 목표 정확도: 전체 90% 이상
