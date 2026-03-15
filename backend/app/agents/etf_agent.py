"""ETF domain agent – collects data via tools based on intent."""

from __future__ import annotations

import logging
from typing import Any

from app.agents.tools.graph_tool import traverse_graph
from app.agents.tools.keyword_tool import search_keywords
from app.agents.tools.rdb_tool import query_rdb
from app.agents.tools.vector_tool import search_vectors
from app.models.graph import Subgraph, SubgraphEdge, SubgraphNode
from app.models.intent import Intent, RetrievalPlan
from app.models.search import FusedResult, RdbRecord

logger = logging.getLogger(__name__)


class AgentResult:
    def __init__(self) -> None:
        self.agent_type: str = "etf"
        self.subgraph: Subgraph = Subgraph()
        self.rdb_data: list[RdbRecord] = []
        self.tools_used: list[str] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.executed_queries: list[str] = []
        self.error: str | None = None


class EtfAgent:
    """ETF domain agent that selects tools based on intent and retrieval plan."""

    def __init__(self, rdb, neptune, opensearch, embedding) -> None:
        self._rdb = rdb
        self._neptune = neptune
        self._os = opensearch
        self._embedding = embedding

    def process(self, intent: Intent, fused: FusedResult) -> AgentResult:
        result = AgentResult()
        plan = intent.retrieval_plan

        try:
            # RDB tool
            if plan in (RetrievalPlan.RDB_ONLY, RetrievalPlan.RDB_FIRST, RetrievalPlan.HYBRID):
                self._run_rdb(intent, result)

            # Graph tool
            if plan in (RetrievalPlan.GRAPH, RetrievalPlan.HYBRID):
                self._run_graph(intent, result)

            # Vector tool
            if plan in (RetrievalPlan.VECTOR, RetrievalPlan.HYBRID):
                self._run_vector(intent, result)

            # Keyword tool (only for HYBRID with complex queries)
            if plan == RetrievalPlan.HYBRID and intent.complexity == "complex":
                self._run_keyword(intent, result)

        except Exception as e:
            logger.exception("EtfAgent error")
            result.error = str(e)

        return result

    # ------------------------------------------------------------------

    def _run_rdb(self, intent: Intent, result: AgentResult) -> None:
        for entity in intent.entities:
            if entity.type != "product_name":
                continue
            product = self._rdb.get_product_by_name(entity.name)
            if not product:
                continue

            code = product["ksd_fund_code"]
            fields = self._rdb_fields_for_intent(intent.type)
            data = query_rdb(self._rdb, code, fields=fields)
            result.rdb_data.append(RdbRecord(source_table="etf_products", data=data))
            result.tools_used.append("query_rdb")
            result.tool_calls.append({"tool": "query_rdb", "input": {"code": code, "fields": fields}})

    def _run_graph(self, intent: Intent, result: AgentResult) -> None:
        entity_names = [e.name for e in intent.entities if e.type == "product_name"]
        if not entity_names:
            return
        data = traverse_graph(self._neptune, intent.type, entity_names=entity_names)
        nodes = [SubgraphNode(node_id=n["node_id"], labels=n.get("labels", []), properties=n.get("properties", {})) for n in data.get("nodes", [])]
        edges = [SubgraphEdge(edge_id=e["edge_id"], edge_type=e["edge_type"], source_id=e["source_id"], target_id=e["target_id"]) for e in data.get("edges", [])]
        result.subgraph = Subgraph(nodes=nodes, edges=edges)
        result.tools_used.append("traverse_graph")
        result.tool_calls.append({"tool": "traverse_graph", "input": {"entities": entity_names}})
        result.executed_queries.extend(data.get("executed_queries", []))

    def _run_vector(self, intent: Intent, result: AgentResult) -> None:
        query = " ".join(e.name for e in intent.entities) or intent.type
        hits = search_vectors(self._os, self._embedding, query)
        result.tools_used.append("search_vectors")
        result.tool_calls.append({"tool": "search_vectors", "input": {"query": query}, "output_count": len(hits)})

    def _run_keyword(self, intent: Intent, result: AgentResult) -> None:
        query = " ".join(e.name for e in intent.entities) or intent.type
        hits = search_keywords(self._os, query)
        result.tools_used.append("search_keywords")
        result.tool_calls.append({"tool": "search_keywords", "input": {"query": query}, "output_count": len(hits)})

    # ------------------------------------------------------------------

    @staticmethod
    def _rdb_fields_for_intent(intent_type: str) -> list[str]:
        mapping = {
            "etf_fee": [],
            "etf_performance": ["performance"],
            "etf_nav": ["daily_price"],
            "etf_distribution": ["distributions"],
            "etf_holdings": ["holdings"],
            "etf_overview": ["performance"],
            "etf_comparison": ["performance", "holdings"],
            "etf_risk": ["performance", "daily_price"],
        }
        return mapping.get(intent_type, [])
