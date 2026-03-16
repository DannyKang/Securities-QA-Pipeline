"""Stage 4 – Multi-source search based on RouteType / RetrievalPlan."""

from __future__ import annotations

import logging
from typing import Any

from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.rdb_client import RdbClient
from app.config import settings
from app.models.intent import Entity, Intent, RetrievalPlan, RouteType
from app.models.search import ExpandedQuery, RdbRecord, SearchHit, SearchResult

logger = logging.getLogger(__name__)


class MultiSearcher:
    def __init__(
        self,
        rdb: RdbClient,
        opensearch: OpenSearchClient,
        neptune: NeptuneClient,
        embedding: EmbeddingClient,
    ) -> None:
        self._rdb = rdb
        self._os = opensearch
        self._neptune = neptune
        self._embedding = embedding

    def search(
        self,
        intent: Intent,
        expanded: ExpandedQuery,
        query_vector: list[float],
    ) -> SearchResult:
        rd = intent.routing_decision
        if rd is not None:
            return self._search_by_route(rd.route, rd, intent, expanded, query_vector)
        return self._search_by_plan(intent, expanded, query_vector)

    # ------------------------------------------------------------------
    # RouteType-based dispatch (new)
    # ------------------------------------------------------------------

    def _search_by_route(
        self,
        route: RouteType,
        rd: Any,
        intent: Intent,
        expanded: ExpandedQuery,
        query_vector: list[float],
    ) -> SearchResult:
        plan = intent.retrieval_plan
        result = SearchResult(retrieval_plan=plan)

        if route == RouteType.SQL_ONLY:
            result.rdb_records = self._search_rdb(intent)

        elif route == RouteType.VECTOR_ONLY:
            result.vector_hits = self._search_vector(query_vector)
            result.keyword_hits = self._search_keyword(expanded)

        elif route == RouteType.GRAPH_ONLY:
            result.graph_hits = self._search_graph(intent.entities)

        elif route == RouteType.SQL_THEN_VECTOR:
            result.rdb_records = self._search_rdb(intent)
            result.vector_hits = self._search_vector(query_vector)
            result.keyword_hits = self._search_keyword(expanded)

        elif route == RouteType.GRAPH_THEN_VECTOR:
            result.graph_hits = self._search_graph(intent.entities)
            result.vector_hits = self._search_vector(query_vector)

        elif route == RouteType.PARALLEL_ALL:
            result.rdb_records = self._search_rdb(intent)
            result.keyword_hits = self._search_keyword(expanded)
            result.vector_hits = self._search_vector(query_vector)
            result.graph_hits = self._search_graph(intent.entities)

        elif route == RouteType.CLARIFY_OR_TOP2_FANOUT:
            result.rdb_records = self._search_rdb(intent)
            result.keyword_hits = self._search_keyword(expanded)
            result.vector_hits = self._search_vector(query_vector)
            result.graph_hits = self._search_graph(intent.entities)

        # Execute secondary route sources for top-2 fan-out
        if rd and rd.fallback.strategy == "top2_fanout" and rd.fallback.secondary_route:
            self._merge_secondary(rd.fallback.secondary_route, intent, expanded, query_vector, result)

        return result

    def _merge_secondary(
        self,
        secondary: RouteType,
        intent: Intent,
        expanded: ExpandedQuery,
        query_vector: list[float],
        result: SearchResult,
    ) -> None:
        """Add sources required by secondary route that aren't already populated."""
        needs_rdb = secondary in (
            RouteType.SQL_ONLY, RouteType.SQL_THEN_VECTOR, RouteType.PARALLEL_ALL,
        )
        needs_vector = secondary in (
            RouteType.VECTOR_ONLY, RouteType.SQL_THEN_VECTOR,
            RouteType.GRAPH_THEN_VECTOR, RouteType.PARALLEL_ALL,
        )
        needs_keyword = needs_vector
        needs_graph = secondary in (
            RouteType.GRAPH_ONLY, RouteType.GRAPH_THEN_VECTOR, RouteType.PARALLEL_ALL,
        )

        if needs_rdb and not result.rdb_records:
            result.rdb_records = self._search_rdb(intent)
        if needs_keyword and not result.keyword_hits:
            result.keyword_hits = self._search_keyword(expanded)
        if needs_vector and not result.vector_hits:
            result.vector_hits = self._search_vector(query_vector)
        if needs_graph and not result.graph_hits:
            result.graph_hits = self._search_graph(intent.entities)

    # ------------------------------------------------------------------
    # Legacy RetrievalPlan-based dispatch (backward compatibility)
    # ------------------------------------------------------------------

    def _search_by_plan(
        self,
        intent: Intent,
        expanded: ExpandedQuery,
        query_vector: list[float],
    ) -> SearchResult:
        plan = intent.retrieval_plan
        result = SearchResult(retrieval_plan=plan)

        if plan in (
            RetrievalPlan.RDB_ONLY,
            RetrievalPlan.RDB_FIRST,
            RetrievalPlan.HYBRID,
        ):
            result.rdb_records = self._search_rdb(intent)

        if plan == RetrievalPlan.RDB_ONLY:
            return result

        if plan in (RetrievalPlan.KEYWORD, RetrievalPlan.RDB_FIRST, RetrievalPlan.HYBRID):
            result.keyword_hits = self._search_keyword(expanded)

        if plan in (RetrievalPlan.VECTOR, RetrievalPlan.HYBRID):
            result.vector_hits = self._search_vector(query_vector)

        if plan in (RetrievalPlan.GRAPH, RetrievalPlan.HYBRID):
            result.graph_hits = self._search_graph(intent.entities)

        return result

    # ------------------------------------------------------------------
    # RDB
    # ------------------------------------------------------------------

    def _search_rdb(self, intent: Intent) -> list[RdbRecord]:
        records: list[RdbRecord] = []
        try:
            for entity in intent.entities:
                if entity.type != "product_name":
                    continue
                product = self._rdb.get_product_by_name(entity.name)
                if not product:
                    continue

                code = product["ksd_fund_code"]
                records.append(RdbRecord(source_table="etf_products", data=self._serialise(product)))

                # Fetch intent-specific tables
                itype = intent.type
                if itype in ("etf_fee", "etf_overview", "etf_comparison"):
                    pass  # product already has total_expense_ratio
                if itype in ("etf_performance", "etf_comparison"):
                    perf = self._rdb.get_performance(code)
                    if perf:
                        records.append(RdbRecord(source_table="etf_performance", data=self._serialise(perf)))
                if itype == "etf_nav":
                    prices = self._rdb.get_daily_price(code, limit=5)
                    for p in prices:
                        records.append(RdbRecord(source_table="etf_daily_prices", data=self._serialise(p)))
                if itype in ("etf_holdings", "etf_comparison"):
                    holdings = self._rdb.get_holdings(code)
                    for h in holdings[:20]:
                        records.append(RdbRecord(source_table="etf_holdings", data=self._serialise(h)))
                if itype == "etf_distribution":
                    dists = self._rdb.get_distributions(code)
                    for d in dists[:10]:
                        records.append(RdbRecord(source_table="etf_distributions", data=self._serialise(d)))
        except Exception:
            logger.exception("RDB search failed")
        return records

    # ------------------------------------------------------------------
    # Keyword (BM25)
    # ------------------------------------------------------------------

    def _search_keyword(self, expanded: ExpandedQuery) -> list[SearchHit]:
        try:
            query_text = expanded.expanded
            if expanded.bm25_synonyms:
                query_text += " " + " ".join(expanded.bm25_synonyms[:5])
            hits = self._os.search_text("chunk", query_text, size=settings.keyword_search_top_k)
            return [
                SearchHit(
                    source="keyword",
                    node_id=h.get("_id"),
                    score=h.get("_score", 0.0),
                    content=h.get("content", h.get("text", "")),
                    metadata=h,
                )
                for h in hits
            ]
        except Exception:
            logger.exception("Keyword search failed")
            return []

    # ------------------------------------------------------------------
    # Vector (kNN)
    # ------------------------------------------------------------------

    def _search_vector(self, vector: list[float]) -> list[SearchHit]:
        try:
            hits = self._os.search_knn("chunk", vector, k=settings.vector_search_top_k)
            return [
                SearchHit(
                    source="vector",
                    node_id=h.get("_id"),
                    score=h.get("_score", 0.0),
                    content=h.get("content", h.get("text", "")),
                    metadata=h,
                )
                for h in hits
            ]
        except Exception:
            logger.exception("Vector search failed")
            return []

    # ------------------------------------------------------------------
    # Graph (Neptune OpenCypher)
    # ------------------------------------------------------------------

    def _search_graph(self, entities: list[Entity]) -> list[SearchHit]:
        hits: list[SearchHit] = []
        try:
            for entity in entities:
                rows = self._neptune.execute(
                    "MATCH (n)-[r]-(m) WHERE n.name CONTAINS $name "
                    "RETURN n, type(r) AS rel, m LIMIT 30",
                    {"name": entity.name},
                )
                for row in rows:
                    n = row.get("n", {})
                    m = row.get("m", {})
                    hits.append(
                        SearchHit(
                            source="graph",
                            node_id=str(n.get("~id", "")),
                            score=1.0,
                            content=f"{n.get('name','')} -[{row.get('rel','')}]-> {m.get('name','')}",
                            metadata={"from": n, "rel": row.get("rel"), "to": m},
                        )
                    )
        except Exception:
            logger.exception("Graph search failed")
        return hits

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _serialise(row: dict[str, Any]) -> dict[str, Any]:
        """Convert non-serialisable types (date, Decimal) to strings."""
        out: dict[str, Any] = {}
        for k, v in row.items():
            if hasattr(v, "isoformat"):
                out[k] = v.isoformat()
            elif hasattr(v, "__float__"):
                out[k] = float(v)
            else:
                out[k] = v
        return out
