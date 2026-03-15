"""Stage 5 – Result fusion: RDB-first + RRF merge + dedup."""

from __future__ import annotations

import logging

from app.config import settings
from app.models.search import FusedResult, RdbRecord, SearchHit, SearchResult

logger = logging.getLogger(__name__)


class ResultFusioner:
    """Merge multi-source search results with RDB priority."""

    def fuse(self, search_result: SearchResult) -> FusedResult:
        # 1. RDB records pass through as-is (highest priority)
        rdb_records = list(search_result.rdb_records)

        # 2. RRF fusion of keyword + vector hits
        keyword = search_result.keyword_hits
        vector = search_result.vector_hits
        total_before = len(keyword) + len(vector)

        if keyword and vector:
            fused_hits = self._rrf(keyword, vector, k=settings.rrf_k)
            strategy = "rrf"
        elif keyword:
            fused_hits = sorted(keyword, key=lambda h: h.score, reverse=True)
            strategy = "keyword_only"
        elif vector:
            fused_hits = sorted(vector, key=lambda h: h.score, reverse=True)
            strategy = "vector_only"
        else:
            fused_hits = []
            strategy = "none"

        # 3. Append graph hits (separate structural info)
        graph = search_result.graph_hits
        total_before += len(graph)
        fused_hits.extend(graph)

        # 4. Dedup by node_id
        seen: set[str] = set()
        deduped: list[SearchHit] = []
        for hit in fused_hits:
            key = hit.node_id or hit.content[:80]
            if key in seen:
                continue
            seen.add(key)
            deduped.append(hit)

        # 5. Top K
        top_k = settings.vector_search_top_k * 2  # generous limit
        ranked = deduped[:top_k]

        return FusedResult(
            ranked_items=ranked,
            rdb_records=rdb_records,
            fusion_strategy=strategy,
            total_before_dedup=total_before,
        )

    # ------------------------------------------------------------------

    @staticmethod
    def _rrf(
        list_a: list[SearchHit],
        list_b: list[SearchHit],
        k: int = 60,
    ) -> list[SearchHit]:
        scores: dict[str, float] = {}
        items: dict[str, SearchHit] = {}

        for rank, hit in enumerate(list_a, start=1):
            key = hit.node_id or hit.content[:80]
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            items.setdefault(key, hit)

        for rank, hit in enumerate(list_b, start=1):
            key = hit.node_id or hit.content[:80]
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            items.setdefault(key, hit)

        ranked_keys = sorted(scores, key=lambda x: scores[x], reverse=True)
        result: list[SearchHit] = []
        for key in ranked_keys:
            hit = items[key]
            hit.score = scores[key]
            result.append(hit)
        return result
