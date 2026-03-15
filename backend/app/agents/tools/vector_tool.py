"""Agent tool – OpenSearch kNN vector search."""

from __future__ import annotations

from typing import Any


def search_vectors(
    opensearch_client: Any,
    embedding_client: Any,
    query: str,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """Perform semantic similarity search on chunk index."""
    vector = embedding_client.embed(query)
    hits = opensearch_client.search_knn("chunk", vector, k=top_k)
    return [
        {
            "id": h.get("_id", ""),
            "score": h.get("_score", 0.0),
            "content": h.get("content", h.get("text", "")),
        }
        for h in hits
    ]
