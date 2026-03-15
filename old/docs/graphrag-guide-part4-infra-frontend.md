# Part 4: 인프라 및 프론트엔드

> AWS 인프라 구성 (CDK), 프론트엔드 구현, 그리고 기술 학습 로드맵 가이드

---

## 1. AWS 인프라 (CDK)

### 필요 기술
- **AWS CDK v2 (TypeScript)** — Infrastructure as Code
- **VPC 네트워킹** — 서브넷 격리, VPC 엔드포인트
- **Amazon EKS** — Kubernetes 클러스터 관리
- **IRSA** — 포드별 IAM 역할 부여

### 구현 가이드

**핵심 소스:** `cdk-app/lib/`

**3개 스택 구성:**

```
┌─────────────────────────────────────────────┐
│ Stack 1: VpcStack                           │
│  VPC (2 AZ)                                 │
│  ├── 퍼블릭 서브넷 (ALB)                     │
│  ├── 앱 프라이빗 서브넷 (EKS 워커)            │
│  └── 데이터 프라이빗 서브넷 (Neptune)          │
│  VPC 엔드포인트: S3, Bedrock, STS, ECR 등     │
├─────────────────────────────────────────────┤
│ Stack 2: DataStack                          │
│  Neptune Serverless (2.5~128 NCU)           │
│  OpenSearch Serverless (AOSS)               │
│  S3 버킷 × 2 (원본문서, 파싱결과)             │
├─────────────────────────────────────────────┤
│ Stack 3: EksStack                           │
│  EKS 1.33 (m5.xlarge, 2~4 노드)             │
│  ALB Ingress Controller                     │
│  IRSA 서비스 계정 (Neptune/AOSS/Bedrock/S3)  │
│  ECR 레포 × 2 (backend, frontend)           │
└─────────────────────────────────────────────┘
```

**네트워크 보안 설계:**
- Neptune은 데이터 프라이빗 서브넷에 완전 격리
- EKS → Neptune: 보안 그룹 인바운드 8182 허용
- EKS → OpenSearch: VPC 엔드포인트 경유
- EKS → Bedrock: VPC 엔드포인트 경유 (인터넷 미경유)
- ALB만 퍼블릭 서브넷에 노출

**IRSA (IAM Roles for Service Accounts):**
```
EKS Pod → Kubernetes ServiceAccount → IAM Role
                                        ├── neptune-db:* (Gremlin 실행)
                                        ├── aoss:* (OpenSearch 접근)
                                        ├── bedrock:InvokeModel (LLM/임베딩)
                                        └── s3:GetObject/PutObject (문서/체크포인트)
```

---

## 2. 프론트엔드 (Next.js)

### 필요 기술
- **Next.js 15 (App Router)** — 서버 컴포넌트, API 라우트
- **React 19** — 클라이언트 인터랙션
- **Vercel AI SDK (`useChat`)** — SSE 스트림 처리
- **Cytoscape.js** — 그래프 시각화
- **Tailwind CSS** — 스타일링

### 구현 가이드

**핵심 소스:**
- `frontend-app/app/` — 페이지 및 API 라우트
- `frontend-app/components/` — UI 컴포넌트
- `frontend-app/lib/` — 유틸리티

**듀얼 패널 레이아웃:**
```
┌──────────────────────┬────────────────────────────┐
│   좌측 (45%)          │   우측 (55%)                │
│   채팅 패널           │   그래프 시각화 패널          │
│                      │                            │
│  ┌────────────────┐  │  ┌────────────────────────┐│
│  │ PersonaSwitcher│  │  │ GraphVisualizer        ││
│  │ ScenarioPresets│  │  │ (Cytoscape.js)         ││
│  ├────────────────┤  │  │                        ││
│  │ ChatMessage ×N │  │  │ AnimationController    ││
│  │  - 마크다운     │  │  │ (단계별 탐색 재생)      ││
│  │  - 출처 표시    │  │  ├────────────────────────┤│
│  │  - 환각 배지    │  │  │ PipelineTrack          ││
│  ├────────────────┤  │  │ (11단계 타임라인)        ││
│  │ 입력창         │  │  │                        ││
│  └────────────────┘  │  └────────────────────────┘│
└──────────────────────┴────────────────────────────┘
```

**SSE 스트림 처리 (API Route):**
```typescript
// frontend-app/app/api/chat/route.ts 핵심 구조
export async function POST(req: Request) {
  // 1. 백엔드 SSE 스트림 연결
  const backendStream = await fetch(`${BACKEND_URL}/v1/chat`, { ... });

  // 2. Vercel AI SDK 데이터 스트림으로 변환
  const stream = new ReadableStream({
    async start(controller) {
      // 백엔드 이벤트 타입별 처리:
      // "stage"         → 파이프라인 단계 이벤트 (PipelineTrack용)
      // "agent"         → 에이전트 실행 이벤트
      // "answer_chunk"  → 텍스트 청크 (ChatMessage용)
      // "done"          → 소스, 서브그래프, RBAC 어노테이션
    }
  });
}
```

**Cytoscape.js 그래프 시각화:**
```typescript
// GraphVisualizer 핵심 설정
const cytoscapeConfig = {
  layout: { name: 'fcose' },  // Force-directed 레이아웃
  style: [
    // 노드 타입별 색상/크기 구분
    { selector: 'node[type="FUND_Product"]', style: { 'background-color': '#4A90D9' } },
    { selector: 'node[type="CORP_Company"]', style: { 'background-color': '#E67E22' } },
    { selector: 'node[type="MACRO_Indicator"]', style: { 'background-color': '#27AE60' } },
    // 엣지 스타일
    { selector: 'edge', style: { 'curve-style': 'bezier', 'target-arrow-shape': 'triangle' } },
  ]
};
```

**AnimationController (탐색 애니메이션):**
- 에이전트 실행 이벤트(`traversal_events`)를 시간순 재생
- 노드/엣지 하이라이트로 그래프 탐색 과정 시각화
- 재생/일시정지/스킵 컨트롤

---

## 3. 기술 학습 로드맵

GraphRAG 시스템을 직접 구축하기 위한 단계별 학습 순서입니다.

### Phase 1: 기반 기술 (2-3주)

| 순서 | 기술 | 학습 내용 | 리소스 |
|------|------|----------|--------|
| 1 | Python async/await | asyncio, FastAPI 비동기 패턴 | FastAPI 공식 문서 |
| 2 | Gremlin 쿼리 언어 | 그래프 탐색 기본 (V, E, out, in, path, valueMap) | Apache TinkerPop 문서 |
| 3 | 벡터 검색 개념 | 임베딩, k-NN, HNSW 알고리즘 | OpenSearch k-NN 플러그인 문서 |
| 4 | Bedrock API | Claude 호출, Titan 임베딩, 스트리밍 | AWS Bedrock 개발자 가이드 |

### Phase 2: 데이터 파이프라인 (2-3주)

| 순서 | 기술 | 학습 내용 |
|------|------|----------|
| 5 | 온톨로지 설계 | 도메인 모델링, 노드/엣지 스키마 정의 |
| 6 | LLM 기반 추출 | 프롬프트 엔지니어링으로 엔티티/관계 추출 |
| 7 | 엔티티 해소 | 동일 엔티티 탐지, master_node_id 체계 |
| 8 | Neptune 적재 | Gremlin addV/addE, 배치 처리, GraphSON 파싱 |
| 9 | OpenSearch 인덱싱 | AOSS 인덱스 설계, Nori 분석기, 벡터 필드 |

### Phase 3: QA 파이프라인 (3-4주)

| 순서 | 기술 | 학습 내용 |
|------|------|----------|
| 10 | 의도 분류 | 키워드 매칭 + LLM 폴백 캐스케이드 |
| 11 | 하이브리드 검색 | BM25 + k-NN 병합, RRF 알고리즘 |
| 12 | 그래프 탐색 에이전트 | BaseAgent 패턴, 네임스페이스 격리, 폴백 전략 |
| 13 | 템플릿 라우팅 | 의도→Gremlin 템플릿, 파라미터 주입, 보안 |
| 14 | 답변 생성 | 서브그래프 컨텍스트 프롬프트, 인용 체계 |
| 15 | 환각 검증 | 3계층 스코어링, 토폴로지 충실도 |

### Phase 4: 시스템 통합 (2-3주)

| 순서 | 기술 | 학습 내용 |
|------|------|----------|
| 16 | SSE 스트리밍 | FastAPI StreamingResponse, 프론트 SSE 소비 |
| 17 | 보안/RBAC | 인젝션 방어, 페르소나 기반 접근 제어 |
| 18 | CDK 인프라 | VPC/Neptune/AOSS/EKS 스택 구성 |
| 19 | 컨테이너 배포 | Dockerfile, EKS 배포, IRSA 설정 |
| 20 | 테스트 | 단위 테스트(pytest/jest), 시나리오 평가 |

---

## 4. 핵심 설계 원칙 요약

### 4.1 검색 품질 원칙
- **다중 경로 검색**: 단일 검색 방식에 의존하지 않고, 3-브랜치 적응적 검색으로 recall 확보
- **RRF 퓨전**: 이종 검색 결과를 순위 기반으로 통합하여 precision 향상
- **용어 확장**: 도메인 약어/동의어 처리로 검색 누락 방지

### 4.2 답변 신뢰성 원칙
- **Evidence-only 생성**: 서브그래프 데이터만으로 답변, 외부 지식 사용 금지
- **강제 인용**: `<<CITE:node_id>>` 태그로 모든 주장에 출처 명시
- **3계층 환각 검증**: 쿼리 출처 + 주장 커버리지 + 토폴로지 충실도

### 4.3 보안 원칙
- **심층 방어**: Stage 0 인젝션 차단 → Stage 6 에이전트 RBAC → Stage 8 서브그래프 RBAC
- **최소 권한**: IRSA로 포드별 필요 최소 AWS 권한만 부여
- **네트워크 격리**: Neptune은 데이터 서브넷 완전 격리, VPC 엔드포인트 경유

### 4.4 운영 안정성 원칙
- **폴백 캐스케이드**: 모든 단계에 폴백 전략 (검색 3-브랜치, 에이전트 4-레벨, 분류 3-티어)
- **체크포인트/리플레이**: 장시간 파이프라인의 중간 실패 복구
- **스트리밍 응답**: SSE로 사용자 대기 시간 최소화

---

## 5. 참고 프로젝트 문서

| 문서 | 경로 | 내용 |
|------|------|------|
| 프로젝트 README | `README.md` | 전체 프로젝트 소개 |
| 백엔드 README | `backend-app/README.md` | 백엔드 설정 및 실행 가이드 |
| 프론트엔드 README | `frontend-app/README.md` | 프론트엔드 설정 및 실행 가이드 |
| CDK README | `cdk-app/README.md` | 인프라 배포 가이드 |
| 시스템 기술 보고서 | `docs/system-technical-report.md` | 전체 시스템 아키텍처 상세 |
| 빌드/배포 가이드 | `docs/build-and-deploy-guide.md` | 빌드 및 배포 절차 |
| 평가 시나리오 | `docs/evaluation-scenarios.md` | 테스트 시나리오 및 평가 기준 |
