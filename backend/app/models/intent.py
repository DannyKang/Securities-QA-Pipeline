"""Intent, Entity, and RetrievalPlan models."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RetrievalPlan(str, Enum):
    RDB_ONLY = "RDB_ONLY"
    RDB_FIRST = "RDB_FIRST"
    KEYWORD = "KEYWORD"
    VECTOR = "VECTOR"
    GRAPH = "GRAPH"
    HYBRID = "HYBRID"


class Entity(BaseModel):
    name: str
    type: str = "product_name"  # product_name | company_name | indicator
    value: str = ""
    confidence: float = 1.0


class Intent(BaseModel):
    type: str = "etf_general"
    confidence: float = 0.0
    original_query: str = ""
    domains: list[str] = Field(default_factory=lambda: ["etf"])
    entities: list[Entity] = Field(default_factory=list)
    complexity: str = "simple"  # simple | complex
    is_cross_domain: bool = False
    retrieval_plan: RetrievalPlan = RetrievalPlan.HYBRID
