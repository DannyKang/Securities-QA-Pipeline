# Build & Deploy Guide — Securities GraphRAG

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.12+ | Backend runtime |
| Node.js | 20+ (LTS) | Frontend + CDK |
| Docker | 24+ | Container builds |
| AWS CLI | 2.x | AWS access, ECR login, kubectl config |
| AWS CDK | 2.x | Infrastructure provisioning (via cdk-app/node_modules) |
| kubectl | 1.28+ | Kubernetes cluster management |

**AWS Permissions**: Bedrock (Claude Sonnet/Opus, Titan Embed), Neptune, OpenSearch Serverless, S3, EKS, ECR, IAM, VPC

---

## 1. Infrastructure (cdk-app/)

### 1.1 CDK Deploy

```bash
cd cdk-app
npm install

# Bootstrap (first time only)
npx cdk bootstrap --region us-west-2

# Synthesize (preview)
npx cdk synth

# Deploy all 3 stacks
npx cdk deploy --all --require-approval never
```

### 1.2 Stacks

| Order | Stack | Resources |
|-------|-------|-----------|
| 1 | `securities-graphrag-vpc` | VPC (2 AZ, 3-tier subnets), Security Groups, VPC Endpoints |
| 2 | `securities-graphrag-data` | Neptune Serverless, OpenSearch Serverless (AOSS), S3 Buckets |
| 3 | `securities-graphrag-eks` | EKS Cluster, Managed NodeGroup, ECR Repos, IRSA, K8s Manifests |

### 1.3 Post-Deploy: Configure kubectl

```bash
aws eks update-kubeconfig \
  --name securities-graphrag-cluster \
  --region us-west-2

# Verify
kubectl get nodes
kubectl get pods -n securities-graphrag
```

---

## 2. Backend (backend-app/)

### 2.1 Local Development

```bash
cd backend-app

# Install dependencies
pip install -e ".[dev]"

# Verify
python3 -c "from app.main import app; print('OK')"

# Run tests (491 tests)
python3 -m pytest tests/ -v --tb=short

# Run locally (requires AWS credentials + env vars)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 2.2 Environment Variables

All settings are defined in `app/config.py` (Pydantic Settings). They can be overridden via environment variables with the same name (case-insensitive).

| Variable | Description | Default |
|----------|-------------|---------|
| `neptune_endpoint` | Neptune cluster endpoint | `localhost` |
| `neptune_port` | Neptune HTTP port | `8182` |
| `opensearch_endpoint` | AOSS collection endpoint (full URL) | *(required)* |
| `opensearch_index` | AOSS index name | `securities-vectors` |
| `opensearch_region` | AWS region for AOSS | `us-west-2` |
| `bedrock_region` | AWS region for Bedrock | `us-west-2` |
| `bedrock_opus_model_id` | Opus model for pipeline extraction | `us.anthropic.claude-opus-4-6-v1` |
| `bedrock_sonnet_model_id` | Sonnet model for answer generation | `us.anthropic.claude-sonnet-4-6` |
| `bedrock_embedding_model_id` | Embedding model | `amazon.titan-embed-text-v2:0` |
| `documents_bucket` | S3 bucket for source PDFs | *(required)* |
| `parsed_bucket` | S3 bucket for pipeline checkpoints | *(required)* |
| `vector_search_top_k` | Top-K vector search results | `5` |
| `rrf_pool_size` | RRF candidate pool size | `50` |
| `rrf_k` | RRF ranking constant | `60` |
| `intent_confidence_threshold` | Min confidence for keyword intent | `0.5` |
| `log_level` | Logging level | `INFO` |

### 2.3 Docker Build & Push

```bash
cd backend-app

# Build
docker build -t securities-graphrag-backend .

# Login to ECR
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=us-west-2
aws ecr get-login-password --region $REGION | \
  docker login --username AWS --password-stdin $ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com

# Tag & Push
docker tag securities-graphrag-backend:latest \
  $ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/backend-app:latest
docker push \
  $ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/backend-app:latest
```

### 2.4 EKS Deploy

```bash
# Rolling restart (picks up new image)
kubectl rollout restart deployment/fastapi -n securities-graphrag

# Verify
kubectl get pods -n securities-graphrag -l app=fastapi
kubectl logs -f deployment/fastapi -n securities-graphrag --tail=20
```

---

## 3. Frontend (frontend-app/)

### 3.1 Local Development

```bash
cd frontend-app

# Install dependencies
npm install

# TypeScript check
npx tsc --noEmit

# Run tests (95 tests)
npx jest --verbose

# Dev server (Turbopack)
npm run dev

# Production build
npm run build
```

### 3.2 Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `GRAPHRAG_BACKEND_URL` | Backend API base URL | `http://localhost:8000` |

In EKS, this is set via ConfigMap (`app-config`) to the FastAPI ClusterIP service:
```
GRAPHRAG_BACKEND_URL=http://fastapi.securities-graphrag.svc.cluster.local:80
```

### 3.3 Docker Build & Push

```bash
cd frontend-app

# Build (3-stage: deps → builder → runner)
docker build -t securities-graphrag-frontend .

# Tag & Push
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=us-west-2
docker tag securities-graphrag-frontend:latest \
  $ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/frontend-app:latest
docker push \
  $ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/frontend-app:latest
```

### 3.4 EKS Deploy

```bash
kubectl rollout restart deployment/nextjs -n securities-graphrag
kubectl get pods -n securities-graphrag -l app=nextjs
```

---

## 4. Data Pipeline (Initial Data Load)

After infrastructure is deployed and backend image is running, execute the data pipeline to populate Neptune and OpenSearch.

### 4.1 Upload Source Documents

```bash
# Upload PDF documents to S3
aws s3 cp data/documents/ s3://<YOUR_DOCUMENTS_BUCKET>/ --recursive
```

### 4.2 Run Pipeline

```bash
cd backend-app

# Full pipeline: Phase 0 → 1 → 1.5 → 2 → 2.5 → 3 (Neptune) → 4 (OpenSearch)
python3 run_pipeline.py

# Or individual phases:
python3 run_load.py          # Phase 3 only (Neptune load from cached extraction)
python3 run_index_only.py    # Phase 4 only (OpenSearch index from cached extraction)
python3 reindex_opensearch.py # Re-index OpenSearch (delete + recreate index)
```

### 4.3 Verify Data

```bash
# Neptune vertex count
curl -s "https://<NEPTUNE_ENDPOINT>:8182/gremlin" \
  -d '{"gremlin": "g.V().count()"}' \
  --aws-sigv4 "aws:amz:us-west-2:neptune-db"
# Expected: 813

# OpenSearch document count
curl -s "https://<AOSS_ENDPOINT>/securities-vectors/_count" \
  --aws-sigv4 "aws:amz:us-west-2:aoss"
# Expected: 813
```

---

## 5. Evaluation

### 5.1 Run E2E Evaluation (91 scenarios)

```bash
cd backend-app

# Run against live API (requires deployed backend)
python3 tests/evaluation/run_evaluation.py
```

**Output**:
- `aidlc-docs/construction/build-and-test/evaluation-results.json` — Raw results
- `aidlc-docs/construction/build-and-test/evaluation-report.txt` — Summary report

### 5.2 Evaluation Dimensions

| Dimension | Pass Criteria |
|-----------|---------------|
| Intent | Classified intent matches expected |
| Vector | Vector search returns ≥ 1 result |
| Template | At least 1 Gremlin query generated |
| Subgraph | At least 1 node retrieved |
| Answer | Validation keyword hit rate ≥ 40% |

### 5.3 Run Unit Tests

```bash
# Backend (491 tests)
cd backend-app && python3 -m pytest tests/ -v --tb=short

# Frontend (95 tests)
cd frontend-app && npx jest --verbose
```

---

## 6. Kubernetes Architecture

### 6.1 Namespace: `securities-graphrag`

```
┌─ ALB Ingress ──────────────────────────────┐
│  /v1/*  → fastapi service (port 80→8000)   │
│  /*     → nextjs service  (port 80→3000)   │
└────────────────────────────────────────────┘

Deployments:
  fastapi  (2 replicas, HPA 2-6, 500m-1000m CPU, 512Mi-1Gi RAM)
  nextjs   (2 replicas, 250m-500m CPU, 256Mi-512Mi RAM)

Service Accounts (IRSA):
  fastapi-sa → Neptune, AOSS, Bedrock, S3
  nextjs-sa  → minimal
```

### 6.2 Useful Commands

```bash
# Check all resources
kubectl get all -n securities-graphrag

# View logs
kubectl logs -f deployment/fastapi -n securities-graphrag --tail=50
kubectl logs -f deployment/nextjs -n securities-graphrag --tail=50

# Check ingress (ALB endpoint)
kubectl get ingress -n securities-graphrag

# Scale
kubectl scale deployment/fastapi -n securities-graphrag --replicas=3

# ConfigMap (environment variables)
kubectl get configmap app-config -n securities-graphrag -o yaml

# Restart both
kubectl rollout restart deployment/fastapi deployment/nextjs -n securities-graphrag
```

---

## 7. Quick Reference

### Full Rebuild & Deploy (Backend)

```bash
cd backend-app
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=us-west-2
REPO=$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/backend-app

docker build -t $REPO:latest . && \
docker push $REPO:latest && \
kubectl rollout restart deployment/fastapi -n securities-graphrag
```

### Full Rebuild & Deploy (Frontend)

```bash
cd frontend-app
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=us-west-2
REPO=$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/securities-graphrag/frontend-app

npm run build && \
docker build -t $REPO:latest . && \
docker push $REPO:latest && \
kubectl rollout restart deployment/nextjs -n securities-graphrag
```
