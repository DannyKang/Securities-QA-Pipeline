from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Neptune
    neptune_endpoint: str = "localhost"
    neptune_port: int = 8182

    # OpenSearch Serverless (AOSS)
    opensearch_endpoint: str = "https://<YOUR_AOSS_ENDPOINT>.us-west-2.aoss.amazonaws.com"
    opensearch_index: str = "securities-vectors"
    opensearch_region: str = "us-west-2"

    # Bedrock
    bedrock_region: str = "us-west-2"
    bedrock_opus_model_id: str = "us.anthropic.claude-opus-4-6-v1"
    bedrock_sonnet_model_id: str = "us.anthropic.claude-sonnet-4-6"
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"

    # S3
    documents_bucket: str = "securities-graphrag-documents-<ACCOUNT_ID>-us-west-2"
    parsed_bucket: str = "securities-graphrag-parsed-data-<ACCOUNT_ID>-us-west-2"

    # Pipeline
    classification_confidence_threshold: float = 0.7
    quality_retry_max: int = 2
    neptune_max_batch_count: int = 50
    neptune_max_batch_bytes: int = 1_000_000  # 1MB

    # Embedding
    embedding_cache_size: int = 256
    vector_dimension: int = 1024

    # Search (Unit 2)
    vector_search_top_k: int = 5
    rrf_pool_size: int = 50
    rrf_k: int = 60
    entity_resolve_k: int = 3

    # Intent Classification (Unit 2)
    intent_confidence_threshold: float = 0.5

    # Logging
    log_level: str = "INFO"

    model_config = {"env_prefix": ""}


settings = Settings()
