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
from app.models.search import ExecutedQuery, ExpandedQuery, RdbRecord, SearchHit, SearchResult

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
        queries: list[ExecutedQuery] = []
        result = SearchResult(retrieval_plan=plan)

        if route == RouteType.SQL_ONLY:
            result.rdb_records = self._search_rdb(intent, queries)

        elif route == RouteType.VECTOR_ONLY:
            result.vector_hits = self._search_vector(query_vector, queries)
            result.keyword_hits = self._search_keyword(expanded, queries)

        elif route == RouteType.GRAPH_ONLY:
            result.graph_hits = self._search_graph(intent.entities, queries)

        elif route == RouteType.SQL_THEN_VECTOR:
            result.rdb_records = self._search_rdb(intent, queries)
            result.vector_hits = self._search_vector(query_vector, queries)
            result.keyword_hits = self._search_keyword(expanded, queries)

        elif route == RouteType.GRAPH_THEN_VECTOR:
            result.graph_hits = self._search_graph(intent.entities, queries)
            result.vector_hits = self._search_vector(query_vector, queries)

        elif route == RouteType.PARALLEL_ALL:
            result.rdb_records = self._search_rdb(intent, queries)
            result.keyword_hits = self._search_keyword(expanded, queries)
            result.vector_hits = self._search_vector(query_vector, queries)
            result.graph_hits = self._search_graph(intent.entities, queries)

        elif route == RouteType.CLARIFY_OR_TOP2_FANOUT:
            result.rdb_records = self._search_rdb(intent, queries)
            result.keyword_hits = self._search_keyword(expanded, queries)
            result.vector_hits = self._search_vector(query_vector, queries)
            result.graph_hits = self._search_graph(intent.entities, queries)

        # Execute secondary route sources for top-2 fan-out
        if rd and rd.fallback.strategy == "top2_fanout" and rd.fallback.secondary_route:
            self._merge_secondary(rd.fallback.secondary_route, intent, expanded, query_vector, result)

        result.executed_queries = queries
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
        queries: list[ExecutedQuery] = []
        result = SearchResult(retrieval_plan=plan)

        if plan in (
            RetrievalPlan.RDB_ONLY,
            RetrievalPlan.RDB_FIRST,
            RetrievalPlan.HYBRID,
        ):
            result.rdb_records = self._search_rdb(intent, queries)

        if plan == RetrievalPlan.RDB_ONLY:
            result.executed_queries = queries
            return result

        if plan in (RetrievalPlan.KEYWORD, RetrievalPlan.RDB_FIRST, RetrievalPlan.HYBRID):
            result.keyword_hits = self._search_keyword(expanded, queries)

        if plan in (RetrievalPlan.VECTOR, RetrievalPlan.HYBRID):
            result.vector_hits = self._search_vector(query_vector, queries)

        if plan in (RetrievalPlan.GRAPH, RetrievalPlan.HYBRID):
            result.graph_hits = self._search_graph(intent.entities, queries)

        result.executed_queries = queries
        return result

    # ------------------------------------------------------------------
    # RDB
    # ------------------------------------------------------------------

    def _search_rdb(
        self, intent: Intent, queries_out: list[ExecutedQuery] | None = None,
    ) -> list[RdbRecord]:
        records: list[RdbRecord] = []
        try:
            for entity in intent.entities:
                if entity.type != "product_name":
                    continue

                sql = (
                    "SELECT * FROM tiger_etf.etf_products "
                    "WHERE name_ko ILIKE :pattern AND is_active = true "
                    "ORDER BY aum DESC NULLS LAST LIMIT 1"
                )
                params = {"pattern": f"%{entity.name}%"}
                if queries_out is not None:
                    queries_out.append(ExecutedQuery(
                        query_type="sql", query_text=sql,
                        source="etf_products", params=params,
                    ))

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
                    if queries_out is not None:
                        queries_out.append(ExecutedQuery(
                            query_type="sql",
                            query_text="SELECT * FROM tiger_etf.etf_performance WHERE ksd_fund_code = :code ORDER BY as_of_date DESC LIMIT 1",
                            source="etf_performance", params={"code": code},
                        ))
                if itype == "etf_nav":
                    prices = self._rdb.get_daily_price(code, limit=5)
                    for p in prices:
                        records.append(RdbRecord(source_table="etf_daily_prices", data=self._serialise(p)))
                    if queries_out is not None:
                        queries_out.append(ExecutedQuery(
                            query_type="sql",
                            query_text="SELECT * FROM tiger_etf.etf_daily_prices WHERE ksd_fund_code = :code ORDER BY trade_date DESC LIMIT 5",
                            source="etf_daily_prices", params={"code": code},
                        ))
                if itype in ("etf_holdings", "etf_comparison"):
                    holdings = self._rdb.get_holdings(code)
                    for h in holdings[:20]:
                        records.append(RdbRecord(source_table="etf_holdings", data=self._serialise(h)))
                    if queries_out is not None:
                        queries_out.append(ExecutedQuery(
                            query_type="sql",
                            query_text="SELECT * FROM tiger_etf.etf_holdings WHERE ksd_fund_code = :code AND as_of_date = (SELECT MAX(as_of_date) ...) ORDER BY weight_pct DESC",
                            source="etf_holdings", params={"code": code},
                        ))
                if itype == "etf_distribution":
                    dists = self._rdb.get_distributions(code)
                    for d in dists[:10]:
                        records.append(RdbRecord(source_table="etf_distributions", data=self._serialise(d)))
                    if queries_out is not None:
                        queries_out.append(ExecutedQuery(
                            query_type="sql",
                            query_text="SELECT * FROM tiger_etf.etf_distributions WHERE ksd_fund_code = :code ORDER BY ex_date DESC",
                            source="etf_distributions", params={"code": code},
                        ))
        except Exception:
            logger.exception("RDB search failed")
        return records

    # ------------------------------------------------------------------
    # Keyword (BM25)
    # ------------------------------------------------------------------

    def _search_keyword(
        self, expanded: ExpandedQuery, queries_out: list[ExecutedQuery] | None = None,
    ) -> list[SearchHit]:
        try:
            query_text = expanded.expanded
            if expanded.bm25_synonyms:
                query_text += " " + " ".join(expanded.bm25_synonyms[:5])
            if queries_out is not None:
                queries_out.append(ExecutedQuery(
                    query_type="bm25_keyword",
                    query_text=query_text,
                    source="chunk",
                    params={"size": settings.keyword_search_top_k},
                ))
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

    def _search_vector(
        self, vector: list[float], queries_out: list[ExecutedQuery] | None = None,
    ) -> list[SearchHit]:
        try:
            if queries_out is not None:
                queries_out.append(ExecutedQuery(
                    query_type="vector_knn",
                    query_text=f"kNN search on index 'chunk' (k={settings.vector_search_top_k}, dim={len(vector)})",
                    source="chunk",
                    params={"k": settings.vector_search_top_k, "vector_preview": [round(v, 4) for v in vector[:3]]},
                ))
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

    def _search_graph(
        self, entities: list[Entity], queries_out: list[ExecutedQuery] | None = None,
    ) -> list[SearchHit]:
        hits: list[SearchHit] = []
        try:
            cypher = (
                "MATCH (n)-[r]-(m) WHERE n.name CONTAINS $name "
                "RETURN n, type(r) AS rel, m LIMIT 30"
            )
            for entity in entities:
                if queries_out is not None:
                    queries_out.append(ExecutedQuery(
                        query_type="cypher",
                        query_text=cypher.replace("$name", f"'{entity.name}'"),
                        source="neptune",
                        params={"name": entity.name},
                    ))
                rows = self._neptune.execute(cypher, {"name": entity.name})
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
