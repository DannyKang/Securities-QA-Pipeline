"""Intent, Entity, RetrievalPlan, and Routing Decision models."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Legacy enum (kept for backward compatibility) ─────────────────────

class RetrievalPlan(str, Enum):
    RDB_ONLY = "RDB_ONLY"
    RDB_FIRST = "RDB_FIRST"
    KEYWORD = "KEYWORD"
    VECTOR = "VECTOR"
    GRAPH = "GRAPH"
    HYBRID = "HYBRID"


# ── New enums for advanced routing ────────────────────────────────────

class IntentFamily(str, Enum):
    """Question nature classification (domain-independent)."""
    STRUCTURED_FACT = "structured_fact"
    SEMANTIC_LOOKUP = "semantic_lookup"
    RELATIONAL_REASONING = "relational_reasoning"
    MIXED_FACT_PLUS_CONTEXT = "mixed_fact_plus_context"
    MIXED_RELATION_PLUS_CONTEXT = "mixed_relation_plus_context"
    MIXED_FULL = "mixed_full"
    AMBIGUOUS = "ambiguous"


class RouteType(str, Enum):
    """Execution strategy for retrieval."""
    SQL_ONLY = "sql_only"
    VECTOR_ONLY = "vector_only"
    GRAPH_ONLY = "graph_only"
    SQL_THEN_VECTOR = "sql_then_vector"
    GRAPH_THEN_VECTOR = "graph_then_vector"
    PARALLEL_ALL = "parallel_all"
    CLARIFY_OR_TOP2_FANOUT = "clarify_or_top2_fanout"


# ── RouteType <-> RetrievalPlan conversion ────────────────────────────

_ROUTE_TO_PLAN: dict[RouteType, RetrievalPlan] = {
    RouteType.SQL_ONLY: RetrievalPlan.RDB_ONLY,
    RouteType.VECTOR_ONLY: RetrievalPlan.VECTOR,
    RouteType.GRAPH_ONLY: RetrievalPlan.GRAPH,
    RouteType.SQL_THEN_VECTOR: RetrievalPlan.RDB_FIRST,
    RouteType.GRAPH_THEN_VECTOR: RetrievalPlan.GRAPH,
    RouteType.PARALLEL_ALL: RetrievalPlan.HYBRID,
    RouteType.CLARIFY_OR_TOP2_FANOUT: RetrievalPlan.HYBRID,
}


def route_to_plan(route: RouteType) -> RetrievalPlan:
    """Convert a RouteType to the legacy RetrievalPlan for backward compatibility."""
    return _ROUTE_TO_PLAN.get(route, RetrievalPlan.HYBRID)


# ── Shared models ─────────────────────────────────────────────────────

class Entity(BaseModel):
    name: str
    type: str = "product_name"  # product_name | company_name | indicator
    value: str = ""
    confidence: float = 1.0


# ── Routing Decision models ───────────────────────────────────────────

class Needs(BaseModel):
    """Which retrieval capabilities the query requires."""
    exact_value: bool = False
    semantic_context: bool = False
    relation_traversal: bool = False


class Fallback(BaseModel):
    """Fallback strategy when routing confidence is low."""
    strategy: str = "none"  # none | top2_fanout | safe_fallback
    secondary_route: Optional[RouteType] = None


class RoutingDecision(BaseModel):
    """Structured routing decision produced by the 3-tier classifier."""
    intent_family: IntentFamily = IntentFamily.AMBIGUOUS
    route: RouteType = RouteType.PARALLEL_ALL
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    entities: list[Entity] = Field(default_factory=list)
    needs: Needs = Field(default_factory=Needs)
    fallback: Fallback = Field(default_factory=Fallback)
    reason: str = ""


# ── Intent (extended, backward compatible) ────────────────────────────

class Intent(BaseModel):
    type: str = "etf_general"
    intent_family: IntentFamily = IntentFamily.AMBIGUOUS
    confidence: float = 0.0
    original_query: str = ""
    domains: list[str] = Field(default_factory=lambda: ["etf"])
    entities: list[Entity] = Field(default_factory=list)
    complexity: str = "simple"  # simple | complex
    is_cross_domain: bool = False
    retrieval_plan: RetrievalPlan = RetrievalPlan.HYBRID
    routing_decision: Optional[RoutingDecision] = None
