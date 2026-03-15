# Securities GraphRAG CDK Infrastructure

증권 온톨로지 GraphRAG 시스템의 AWS 인프라를 AWS CDK (TypeScript)로 정의합니다.

## 스택 구성

```
┌─────────────────────────────────────────────────────────┐
│  securities-graphrag-eks (Stack 3)                      │
│  ┌───────────────────────────────────────────────────┐  │
│  │  EKS Cluster (v1.33)                              │  │
│  │  ├── Managed Node Group (m5.xlarge × 2~4)         │  │
│  │  ├── ALB Ingress Controller                       │  │
│  │  ├── FastAPI Deployment (×2, HPA max 6)           │  │
│  │  ├── Next.js Deployment (×2)                      │  │
│  │  └── IRSA (Neptune, AOSS, Bedrock, S3)            │  │
│  └───────────────────────────────────────────────────┘  │
│  ECR: backend-app, frontend-app                         │
├─────────────────────────────────────────────────────────┤
│  securities-graphrag-data (Stack 2)                     │
│  ├── Neptune Serverless (2.5~128 NCU)                   │
│  ├── OpenSearch Serverless (VECTORSEARCH)                │
│  └── S3 Buckets (documents, parsed-data)                │
├─────────────────────────────────────────────────────────┤
│  securities-graphrag-vpc (Stack 1)                      │
│  ├── VPC 10.0.0.0/16 (2 AZ)                            │
│  ├── 3-tier Subnets (Public / App / Data)               │
│  ├── NAT Gateway (×1)                                   │
│  ├── Security Groups (EKS, Neptune, OpenSearch)         │
│  └── VPC Endpoints (S3, STS, ECR, Bedrock 등)           │
└─────────────────────────────────────────────────────────┘
```

### 스택 의존성

```
VPC Stack ─┬─► Data Stack ─┬─► EKS Stack
           └───────────────┘
```

## 사전 요구사항

- Node.js 20+
- AWS CDK v2 (`npm install -g aws-cdk`)
- AWS CLI 설정 완료
- Amazon Bedrock 모델 액세스 활성화 (Claude, Titan Embedding)

## 배포

### 빠른 배포 (스크립트)

```bash
cd cdk-app
./scripts/deploy.sh
```

### 수동 배포

```bash
cd cdk-app

# 의존성 설치
npm ci

# CDK 부트스트랩 (최초 1회)
npx cdk bootstrap

# 변경사항 확인
npx cdk diff

# 전체 스택 배포
npx cdk deploy --all --require-approval never
```

### kubectl 설정

```bash
aws eks update-kubeconfig --name securities-graphrag-cluster --region ap-northeast-2
```

## 환경 설정

기본 환경 설정은 `lib/config/environments.ts`에 정의되어 있습니다.

| 항목 | 기본값 |
|------|--------|
| 리전 | `ap-northeast-2` |
| VPC AZ | 2 |
| NAT Gateway | 1 |
| EKS 인스턴스 | `m5.xlarge` |
| EKS 노드 수 | 2~4 |
| Neptune NCU | 2.5~128 |

## 주요 리소스

| 리소스 | 이름 |
|--------|------|
| EKS Cluster | `securities-graphrag-cluster` |
| Neptune Cluster | `securities-graphrag-neptune` |
| AOSS Collection | `securities-graphrag` |
| ECR (Backend) | `securities-graphrag/backend-app` |
| ECR (Frontend) | `securities-graphrag/frontend-app` |
| K8s Namespace | `securities-graphrag` |

## 트래픽 흐름

```
Internet → ALB → Ingress
                  ├── /v1/* → FastAPI Service (:8000)
                  └── /*    → Next.js Service (:3000)
```

## 삭제

```bash
npx cdk destroy --all --force
```

또는:

```bash
./scripts/teardown.sh
```
