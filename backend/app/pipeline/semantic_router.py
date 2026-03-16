"""Tier 2 – Embedding-based semantic route classification.

Compares the query embedding against pre-computed route exemplar
embeddings using cosine similarity.  Runs in ~1-5 ms per query
after initialisation (exemplar embeddings are cached in memory).
"""

from __future__ import annotations

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.intent import IntentFamily, RouteType

logger = logging.getLogger(__name__)

# ── Route -> IntentFamily default mapping ─────────────────────────────

_ROUTE_TO_FAMILY: Dict[RouteType, IntentFamily] = {
    RouteType.SQL_ONLY: IntentFamily.STRUCTURED_FACT,
    RouteType.VECTOR_ONLY: IntentFamily.SEMANTIC_LOOKUP,
    RouteType.GRAPH_ONLY: IntentFamily.RELATIONAL_REASONING,
    RouteType.SQL_THEN_VECTOR: IntentFamily.MIXED_FACT_PLUS_CONTEXT,
    RouteType.GRAPH_THEN_VECTOR: IntentFamily.MIXED_RELATION_PLUS_CONTEXT,
    RouteType.PARALLEL_ALL: IntentFamily.MIXED_FULL,
    RouteType.CLARIFY_OR_TOP2_FANOUT: IntentFamily.AMBIGUOUS,
}


def route_to_family(route: RouteType) -> IntentFamily:
    """Derive the default IntentFamily from a RouteType."""
    return _ROUTE_TO_FAMILY.get(route, IntentFamily.AMBIGUOUS)


# ── Result model ──────────────────────────────────────────────────────

class SemanticRouterResult(BaseModel):
    route: RouteType
    confidence: float
    intent_family: IntentFamily
    secondary_route: Optional[RouteType] = None
    secondary_confidence: float = 0.0
    all_scores: Dict[str, float] = Field(default_factory=dict)


# ── Cosine similarity ─────────────────────────────────────────────────

def _cosine_similarity(a: List[float], b: List[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


# ── SemanticRouter ────────────────────────────────────────────────────

_DEFAULT_EXEMPLAR_PATH = os.path.join(
    os.path.dirname(__file__), "..", "data", "route_exemplars.json"
)


class SemanticRouter:
    """Embedding-based route classification using cosine similarity.

    Usage::

        router = SemanticRouter(embedding_client)
        router.initialize()              # once at startup
        result = router.classify(vec)    # per request (~1 ms)
    """

    def __init__(
        self,
        embedding_client: Any,
        exemplar_path: Optional[str] = None,
    ) -> None:
        self._embedding = embedding_client
        self._exemplar_path = exemplar_path or _DEFAULT_EXEMPLAR_PATH
        # route_name -> list of embedding vectors
        self._route_embeddings: Dict[str, List[List[float]]] = {}
        self._initialized = False

    # ── Lifecycle ──────────────────────────────────────────────────

    def initialize(self) -> None:
        """Pre-compute exemplar embeddings.  Call once at app startup."""
        try:
            exemplars = self._load_exemplars()
        except Exception:
            logger.warning(
                "Failed to load route exemplars from %s – SemanticRouter disabled",
                self._exemplar_path,
                exc_info=True,
            )
            return

        total = 0
        for route_name, route_data in exemplars.items():
            embeddings: List[List[float]] = []
            for text in route_data.get("exemplars", []):
                try:
                    vec = self._embedding.embed(text)
                    embeddings.append(vec)
                except Exception:
                    logger.warning("Failed to embed exemplar: %s", text[:60])
            if embeddings:
                self._route_embeddings[route_name] = embeddings
                total += len(embeddings)

        if self._route_embeddings:
            self._initialized = True
            logger.info(
                "SemanticRouter initialized: %d routes, %d exemplar embeddings",
                len(self._route_embeddings),
                total,
            )
        else:
            logger.warning("SemanticRouter: no embeddings computed – disabled")

    @property
    def available(self) -> bool:
        return self._initialized

    # ── Classification ────────────────────────────────────────────

    def classify(self, query_vector: List[float]) -> Optional[SemanticRouterResult]:
        """Classify a query vector against exemplar embeddings.

        Returns ``None`` if the router is not initialised.
        """
        if not self._initialized:
            return None

        route_scores: Dict[str, float] = {}
        for route_name, embeddings in self._route_embeddings.items():
            max_sim = max(
                _cosine_similarity(query_vector, emb) for emb in embeddings
            )
            route_scores[route_name] = round(max_sim, 4)

        sorted_routes = sorted(
            route_scores.items(), key=lambda x: x[1], reverse=True
        )

        top1_name, top1_score = sorted_routes[0]
        top2_name, top2_score = (
            sorted_routes[1] if len(sorted_routes) > 1 else (None, 0.0)
        )

        top1_route = RouteType(top1_name)
        top2_route = RouteType(top2_name) if top2_name else None

        return SemanticRouterResult(
            route=top1_route,
            confidence=top1_score,
            intent_family=route_to_family(top1_route),
            secondary_route=top2_route,
            secondary_confidence=top2_score,
            all_scores=route_scores,
        )

    # ── Internal ──────────────────────────────────────────────────

    def _load_exemplars(self) -> Dict[str, Any]:
        with open(self._exemplar_path, encoding="utf-8") as f:
            return json.load(f)
