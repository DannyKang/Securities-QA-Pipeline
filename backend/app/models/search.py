"""Search-related models: queries, hits, and fusion results."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models.intent import RetrievalPlan


class ExpandedQuery(BaseModel):
    original: str
    expanded: str
    synonyms_applied: list[str] = Field(default_factory=list)
    embedding_text: str = ""
    bm25_synonyms: list[str] = Field(default_factory=list)


class RdbRecord(BaseModel):
    source_table: str
    data: dict[str, Any]


class SearchHit(BaseModel):
    source: str  # rdb | keyword | vector | graph
    node_id: Optional[str] = None
    score: float = 0.0
    content: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExecutedQuery(BaseModel):
    """A query executed against a data source, captured for observability."""
    query_type: str  # "sql" | "cypher" | "vector_knn" | "bm25_keyword"
    query_text: str
    source: str = ""  # table/index name
    params: dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    rdb_records: list[RdbRecord] = Field(default_factory=list)
    keyword_hits: list[SearchHit] = Field(default_factory=list)
    vector_hits: list[SearchHit] = Field(default_factory=list)
    graph_hits: list[SearchHit] = Field(default_factory=list)
    retrieval_plan: RetrievalPlan = RetrievalPlan.HYBRID
    executed_queries: list[ExecutedQuery] = Field(default_factory=list)


class FusedResult(BaseModel):
    ranked_items: list[SearchHit] = Field(default_factory=list)
    rdb_records: list[RdbRecord] = Field(default_factory=list)
    fusion_strategy: str = "rrf"
    total_before_dedup: int = 0
