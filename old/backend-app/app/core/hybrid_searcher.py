"""Stage 4: 3-Branch hybrid search engine."""

import asyncio
import logging

from app.clients.opensearch_client import OpenSearchClient
from app.config import settings
from app.models.intent import (
    DOMAIN_NODE_TYPES,
    INTENT_DOMAIN_MAP,
    EntityType,
    Intent,
    IntentType,
)
from app.models.query import EntryNode, ExpandedQuery, SearchBranch, SearchResult

logger = logging.getLogger("graphrag.search")

TOPIC_SEARCH_INTENTS = frozenset({
    IntentType.FUND_HOLDING, IntentType.FUND_RISK, IntentType.FUND_COMPARISON,
    IntentType.CORP_CREDIT, IntentType.CORP_FINANCIAL, IntentType.CORP_INDUSTRY,
    IntentType.MACRO_RATE, IntentType.MACRO_EVENT, IntentType.MACRO_SPREAD,
    IntentType.MACRO_TREND, IntentType.MACRO_RATING_STATUS,
    IntentType.CROSS_FUND_MACRO, IntentType.CROSS_CORP_MACRO, IntentType.CROSS_FUND_CORP,
})

BM25_STOPWORDS = frozenset({
    "은", "는", "이", "가", "을", "를", "의", "에", "에서",
    "으로", "과", "와", "도", "만", "까지", "부터", "에게",
    "한", "하는", "하다", "있는", "없는", "되는", "된",
    "것", "수", "때", "더", "그", "이런", "저런", "어떤",
    "알려줘", "설명해줘", "뭐야", "무엇", "어떻게",
})


def _extract_bm25_keywords(query: str) -> str:
    words = query.split()
    keywords = [w for w in words if w not in BM25_STOPWORDS and len(w) > 1]
    return " ".join(keywords) if keywords else query


def _get_node_types_for_intent(intent: Intent) -> list[str] | None:
    domains = INTENT_DOMAIN_MAP.get(intent.type, [])
    if not domains:
        return None
    node_types: list[str] = []
    for d in domains:
        node_types.extend(DOMAIN_NODE_TYPES.get(d, []))
    return node_types or None


class HybridSearcher:

    def __init__(self, opensearch: OpenSearchClient) -> None:
        self._os = opensearch

    async def search(
        self, query: str, query_vector: list[float], intent: Intent,
        expanded_query: ExpandedQuery | None = None,
    ) -> SearchResult:
        index_name = settings.opensearch_index

        has_entity = bool(intent.entities) and any(
            e.type in (EntityType.FUND_NAME, EntityType.COMPANY_NAME)
            for e in intent.entities
        )

        if has_entity:
            return await self._branch_a(index_name, query_vector, intent)
        elif intent.type in TOPIC_SEARCH_INTENTS:
            return await self._branch_b(index_name, query, query_vector, intent, expanded_query)
        else:
            return await self._branch_c(index_name, query_vector)

    async def _branch_a(
        self, index_name: str, query_vector: list[float], intent: Intent,
    ) -> SearchResult:
        entry_nodes: list[EntryNode] = []
        seen_ids: set[str] = set()
        document_ids: list[str] = []

        for entity in intent.entities:
            if entity.type == EntityType.FUND_NAME:
                node_types = ["FUND_Product"]
            elif entity.type == EntityType.COMPANY_NAME:
                node_types = ["CORP_Company"]
            else:
                continue

            hits = await self._os.search_by_entity_name(
                index_name, entity.value, node_types=node_types,
                k=settings.entity_resolve_k,
            )
            for hit in hits:
                nid = hit["node_id"]
                if nid not in seen_ids:
                    seen_ids.add(nid)
                    entry_nodes.append(self._hit_to_entry(hit))
                    if hit.get("document_id"):
                        document_ids.append(hit["document_id"])

        if document_ids:
            knn_hits = await self._os.search_knn(
                index_name, query_vector, k=settings.vector_search_top_k,
                document_ids=document_ids,
            )
            for hit in knn_hits:
                if hit["node_id"] not in seen_ids:
                    seen_ids.add(hit["node_id"])
                    entry_nodes.append(self._hit_to_entry(hit))

        if len(entry_nodes) < 2:
            fallback_hits = await self._os.search_knn(
                index_name, query_vector, k=settings.vector_search_top_k,
            )
            for hit in fallback_hits:
                if hit["node_id"] not in seen_ids:
                    seen_ids.add(hit["node_id"])
                    entry_nodes.append(self._hit_to_entry(hit))
                if len(entry_nodes) >= settings.vector_search_top_k:
                    break

        return SearchResult(
            entry_nodes=entry_nodes[:settings.vector_search_top_k],
            branch=SearchBranch.A,
            branch_reason="Entity resolved: " + ", ".join(e.value for e in intent.entities),
            search_meta={"document_ids": document_ids},
        )

    async def _branch_b(
        self, index_name: str, query: str, query_vector: list[float],
        intent: Intent, expanded_query: ExpandedQuery | None,
    ) -> SearchResult:
        node_types = _get_node_types_for_intent(intent)
        bm25_keywords = _extract_bm25_keywords(query)
        bm25_synonyms = expanded_query.bm25_synonyms if expanded_query else []

        bm25_task = self._os.search_text_with_synonyms(
            index_name, bm25_keywords, bm25_synonyms,
            k=settings.rrf_pool_size, node_types=node_types,
        )
        knn_task = self._os.search_knn(
            index_name, query_vector, k=settings.rrf_pool_size,
        )
        bm25_results, knn_results = await asyncio.gather(bm25_task, knn_task)

        fused = OpenSearchClient.reciprocal_rank_fusion(
            bm25_results, knn_results,
            k_rrf=settings.rrf_k, top_k=settings.vector_search_top_k,
        )

        return SearchResult(
            entry_nodes=[self._hit_to_entry(h) for h in fused],
            branch=SearchBranch.B,
            branch_reason=f"Topic RRF: {intent.type.value}",
            search_meta={
                "bm25_count": len(bm25_results),
                "knn_count": len(knn_results),
                "node_types_filter": node_types,
            },
        )

    async def _branch_c(
        self, index_name: str, query_vector: list[float],
    ) -> SearchResult:
        knn_hits = await self._os.search_knn(
            index_name, query_vector, k=settings.vector_search_top_k,
        )
        return SearchResult(
            entry_nodes=[self._hit_to_entry(h) for h in knn_hits],
            branch=SearchBranch.C,
            branch_reason="Pure k-NN fallback",
            search_meta={},
        )

    @staticmethod
    def _hit_to_entry(hit: dict) -> EntryNode:
        return EntryNode(
            node_id=hit["node_id"], node_type=hit["node_type"],
            node_label=hit["node_label"], score=hit.get("score", 0.0),
            text_content=hit.get("text_content", ""),
            document_id=hit.get("document_id", ""),
            master_node_id=hit.get("master_node_id", ""),
        )
