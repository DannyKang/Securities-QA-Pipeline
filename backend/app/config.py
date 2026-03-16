"""Application settings loaded from environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- RDB (Aurora PostgreSQL) ---
    database_url: str = "postgresql+psycopg2://postgres:password@localhost:5432/mirae_etf"
    database_url_reader: str = ""

    # --- Graph DB (Neptune) ---
    graph_store: str = ""
    graph_store_reader: str = ""

    # --- Vector DB (OpenSearch Serverless) ---
    vector_store: str = ""

    # --- AWS ---
    aws_region: str = "ap-northeast-2"

    # --- LLM (Bedrock) ---
    response_llm: str = "apac.anthropic.claude-sonnet-4-20250514-v1:0"
    agent_llm: str = ""  # Agent용 모델 (비어있으면 response_llm 사용)
    intent_llm: str = ""  # Intent 분류용 모델 (비어있으면 response_llm 사용)

    # --- Embedding ---
    embedding_model: str = "amazon.titan-embed-text-v2:0"
    embedding_dimension: int = 1024
    embedding_cache_size: int = 256

    # --- Search ---
    vector_search_top_k: int = 5
    keyword_search_top_k: int = 10
    rrf_k: int = 60

    # --- Intent / Routing ---
    intent_confidence_threshold: float = 0.5
    semantic_router_threshold: float = 0.82
    confidence_high_threshold: float = 0.85
    confidence_low_threshold: float = 0.65

    # --- Security ---
    max_query_length: int = 2000

    # --- Neptune ---
    neptune_timeout: int = 30

    # --- Logging ---
    log_level: str = "INFO"

    @property
    def database_url_read(self) -> str:
        return self.database_url_reader or self.database_url

    @property
    def graph_store_read(self) -> str:
        return self.graph_store_reader or self.graph_store

    @property
    def agent_model_id(self) -> str:
        return self.agent_llm or self.response_llm

    @property
    def intent_model_id(self) -> str:
        return self.intent_llm or self.response_llm


settings = Settings()
