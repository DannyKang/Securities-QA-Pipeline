"""Agent tool – OpenSearch BM25 keyword search."""

from __future__ import annotations

from typing import Any


def search_keywords(
    opensearch_client: Any,
    query: str,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """Perform BM25 keyword search on chunk index."""
    hits = opensearch_client.search_text("chunk", query, size=top_k)
    return [
        {
            "id": h.get("_id", ""),
            "score": h.get("_score", 0.0),
            "content": h.get("content", h.get("text", "")),
        }
        for h in hits
    ]
