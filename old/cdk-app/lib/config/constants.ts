export const PROJECT_PREFIX = 'securities-graphrag';

export const STACK_NAMES = {
  VPC: `${PROJECT_PREFIX}-vpc`,
  DATA: `${PROJECT_PREFIX}-data`,
  EKS: `${PROJECT_PREFIX}-eks`,
} as const;

export const RESOURCE_NAMES = {
  // Neptune
  NEPTUNE_CLUSTER: `${PROJECT_PREFIX}-neptune`,
  NEPTUNE_SUBNET_GROUP: `${PROJECT_PREFIX}-neptune-subnet`,

  // OpenSearch Serverless (AOSS)
  OPENSEARCH_COLLECTION: 'securities-graphrag',
  OPENSEARCH_INDEX: 'securities-vectors',

  // S3
  DOCUMENTS_BUCKET: `${PROJECT_PREFIX}-documents`,
  PARSED_BUCKET: `${PROJECT_PREFIX}-parsed-data`,

  // EKS
  EKS_CLUSTER: `${PROJECT_PREFIX}-cluster`,
  EKS_NAMESPACE: 'securities-graphrag',
  FASTAPI_SA: 'fastapi-sa',
  NEXTJS_SA: 'nextjs-sa',

  // ECR
  BACKEND_REPO: `${PROJECT_PREFIX}/backend-app`,
  FRONTEND_REPO: `${PROJECT_PREFIX}/frontend-app`,
} as const;

export const DEFAULT_TAGS: Record<string, string> = {
  Project: 'SecuritiesGraphRAG',
  ManagedBy: 'CDK',
};

export const VECTOR_DIMENSION = 1024; // Bedrock Titan Embed V2
