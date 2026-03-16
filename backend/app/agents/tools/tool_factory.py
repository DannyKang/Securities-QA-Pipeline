"""Factory that creates Strands @tool-decorated functions with injected clients.

Each tool is created via a factory function that captures client instances in a closure,
so the LLM-facing function signature only exposes the parameters the agent should control.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from strands.tools import tool

from app.agents import cypher_templates as tpl

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Shared result collector – tools write structured data here
# ---------------------------------------------------------------------------

class ResultCollector:
    """Mutable container shared across tools within a single agent invocation."""

    def __init__(self) -> None:
        self.rdb_data: list[dict[str, Any]] = []
        self.subgraph_nodes: list[dict[str, Any]] = []
        self.subgraph_edges: list[dict[str, Any]] = []
        self.executed_queries: list[str] = []
        self.tools_used: list[str] = []
        self.tool_calls: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.rdb_data.clear()
        self.subgraph_nodes.clear()
        self.subgraph_edges.clear()
        self.executed_queries.clear()
        self.tools_used.clear()
        self.tool_calls.clear()


# ---------------------------------------------------------------------------
# Name-variant helpers (for graph search)
# ---------------------------------------------------------------------------

_STRIP_SUFFIXES = re.compile(
    r"[\s]*(ETF|펀드|상품|증권|투자신탁)[의를은는이가에]?([\s]+\S*)*$",
    re.IGNORECASE,
)
_BRAND_PREFIX = re.compile(
    r"^(TIGER|KODEX|KBSTAR|ARIRANG|HANARO|SOL|ACE)\s+", re.IGNORECASE
)


def _search_variants(name: str) -> list[str]:
    variants: list[str] = [name]
    stripped = _STRIP_SUFFIXES.sub("", name).strip()
    if stripped and stripped != name:
        variants.append(stripped)
    no_space = stripped.replace(" ", "")
    if no_space and no_space not in variants:
        variants.append(no_space)
    if no_space and not no_space.startswith("미래에셋"):
        mirae = f"미래에셋{no_space}"
        if mirae not in variants:
            variants.append(mirae)
    core = _BRAND_PREFIX.sub("", stripped).strip()
    if core and core not in variants:
        variants.append(core)
    core_ns = core.replace(" ", "")
    if core_ns and core_ns not in variants:
        variants.append(core_ns)
    return variants


def _format_query(template: str, params: dict[str, Any]) -> str:
    q = template
    for key, val in params.items():
        placeholder = f"${key}"
        if isinstance(val, str):
            literal = f"'{val}'"
        elif isinstance(val, (int, float)):
            literal = str(val)
        else:
            literal = f"'{val}'"
        q = q.replace(placeholder, literal)
    return q


# ---------------------------------------------------------------------------
# Tool factories
# ---------------------------------------------------------------------------

def create_tools(
    rdb_client: Any,
    neptune_client: Any,
    opensearch_client: Any,
    embedding_client: Any,
) -> tuple[list[Any], ResultCollector]:
    """Create Strands-compatible tools with injected clients.

    Returns (tools_list, collector) where collector accumulates structured results.
    """
    collector = ResultCollector()

    # ── query_rdb ──────────────────────────────────────────────────────

    @tool(
        name="query_rdb",
        description=(
            "RDB(관계형 데이터베이스)에서 ETF/펀드 마스터 데이터를 조회합니다. "
            "수수료, 수익률, 기준가(NAV), 배당, 보유종목 등 정형 데이터의 Source of Truth입니다. "
            "product_name으로 상품을 검색한 뒤 ksd_fund_code로 상세 데이터를 가져옵니다."
        ),
    )
    def query_rdb_tool(product_name: str, fields: str = "") -> str:
        """Query RDB for ETF/fund master data.

        Args:
            product_name: Name of the product to search (e.g. 'TIGER 미국S&P500').
            fields: Comma-separated additional fields to fetch.
                    Options: holdings, performance, daily_price, distributions.
                    Leave empty for basic product info only.
        """
        collector.tools_used.append("query_rdb")

        product = rdb_client.get_product_by_name(product_name)
        if not product:
            collector.tool_calls.append({
                "tool": "query_rdb",
                "input": {"product_name": product_name},
                "output": "not_found",
            })
            return json.dumps({"error": f"상품을 찾을 수 없습니다: {product_name}"}, ensure_ascii=False)

        code = product["ksd_fund_code"]
        result: dict[str, Any] = {"product": product}

        field_list = [f.strip() for f in fields.split(",") if f.strip()] if fields else []
        for field in field_list:
            if field == "holdings":
                result["holdings"] = rdb_client.get_holdings(code)
            elif field == "performance":
                result["performance"] = rdb_client.get_performance(code)
            elif field == "daily_price":
                result["daily_price"] = rdb_client.get_daily_price(code)
            elif field == "distributions":
                result["distributions"] = rdb_client.get_distributions(code)

        collector.rdb_data.append({"source_table": "etf_products", "data": result})
        collector.executed_queries.append(
            f"[SQL] SELECT * FROM tiger_etf.etf_products WHERE name_ko ILIKE '%{product_name}%' AND is_active = true ORDER BY aum DESC LIMIT 1"
        )
        for field in field_list:
            if field == "holdings":
                collector.executed_queries.append(
                    f"[SQL] SELECT * FROM tiger_etf.etf_holdings WHERE ksd_fund_code = '{code}' ORDER BY weight_pct DESC"
                )
            elif field == "performance":
                collector.executed_queries.append(
                    f"[SQL] SELECT * FROM tiger_etf.etf_performance WHERE ksd_fund_code = '{code}' ORDER BY as_of_date DESC LIMIT 1"
                )
            elif field == "daily_price":
                collector.executed_queries.append(
                    f"[SQL] SELECT * FROM tiger_etf.etf_daily_prices WHERE ksd_fund_code = '{code}' ORDER BY trade_date DESC LIMIT 30"
                )
            elif field == "distributions":
                collector.executed_queries.append(
                    f"[SQL] SELECT * FROM tiger_etf.etf_distributions WHERE ksd_fund_code = '{code}' ORDER BY ex_date DESC"
                )
        collector.tool_calls.append({
            "tool": "query_rdb",
            "input": {"product_name": product_name, "code": code, "fields": field_list},
            "output_keys": list(result.keys()),
        })

        return json.dumps(result, default=str, ensure_ascii=False)

    # ── traverse_graph ─────────────────────────────────────────────────

    @tool(
        name="traverse_graph",
        description=(
            "Neptune Knowledge Graph(Lexical Graph)를 탐색합니다. "
            "엔티티 간 관계, 투자전략, 섹터 구성, 보유종목 관계 등 "
            "문서에서 추출된 구조적 관계 정보를 검색합니다."
        ),
    )
    def traverse_graph_tool(entity_name: str) -> str:
        """Traverse Neptune Lexical Graph for entity relationships.

        Args:
            entity_name: Name of the entity to search (e.g. 'TIGER NVDA-UST 커버드콜').
        """
        collector.tools_used.append("traverse_graph")
        nodes: list[dict] = []
        edges: list[dict] = []

        names = _search_variants(entity_name)

        for name in names:
            # Entity search
            try:
                params = {"name": name, "limit": 10}
                collector.executed_queries.append(_format_query(tpl.ENTITY_SEARCH, params))
                rows = neptune_client.execute(tpl.ENTITY_SEARCH, params)
                for row in rows:
                    n = row.get("n", {})
                    props = n.get("~properties", {})
                    nodes.append({
                        "node_id": str(n.get("~id", "")),
                        "labels": row.get("labels", []),
                        "properties": props,
                    })
            except Exception:
                pass

            # Relationship traversal
            try:
                params = {"etf_name": name}
                collector.executed_queries.append(_format_query(tpl.ENTITY_RELATIONS, params))
                rows = neptune_client.execute(tpl.ENTITY_RELATIONS, params)
                for row in rows:
                    etf = row.get("etf", {})
                    related = row.get("related", {})
                    rel_type = row.get("rel_type", "")
                    etf_id = str(etf.get("~id", ""))
                    related_id = str(related.get("~id", ""))

                    nodes.append({
                        "node_id": etf_id,
                        "labels": etf.get("~labels", []),
                        "properties": etf.get("~properties", {}),
                    })
                    nodes.append({
                        "node_id": related_id,
                        "labels": related.get("~labels", []),
                        "properties": related.get("~properties", {}),
                    })
                    edges.append({
                        "edge_id": f"{etf_id}-{rel_type}-{related_id}",
                        "edge_type": rel_type,
                        "source_id": etf_id,
                        "target_id": related_id,
                    })
            except Exception:
                pass

        # Deduplicate nodes
        seen: set[str] = set()
        for n in nodes:
            nid = n["node_id"]
            if nid and nid not in seen:
                seen.add(nid)
                collector.subgraph_nodes.append(n)

        collector.subgraph_edges.extend(edges)
        collector.tool_calls.append({
            "tool": "traverse_graph",
            "input": {"entity_name": entity_name, "variants": names},
            "output": {"nodes": len(collector.subgraph_nodes), "edges": len(edges)},
        })

        summary_lines = []
        for n in collector.subgraph_nodes[:20]:
            val = n["properties"].get("value") or n["properties"].get("name") or n["node_id"]
            labels = ", ".join(n["labels"]) if n["labels"] else "Unknown"
            summary_lines.append(f"- [{labels}] {val}")
        for e in edges[:20]:
            summary_lines.append(f"- ({e['source_id'][:8]}) -[{e['edge_type']}]-> ({e['target_id'][:8]})")

        return (
            f"그래프 탐색 결과: 노드 {len(collector.subgraph_nodes)}개, 엣지 {len(edges)}개\n"
            + "\n".join(summary_lines)
        )

    # ── search_vectors ─────────────────────────────────────────────────

    @tool(
        name="search_vectors",
        description=(
            "OpenSearch 벡터 검색(kNN)으로 의미적으로 유사한 문서 청크를 검색합니다. "
            "투자설명서, 신탁약관 등 비정형 텍스트에서 관련 정보를 찾을 때 사용합니다."
        ),
    )
    def search_vectors_tool(query: str, top_k: int = 5) -> str:
        """Semantic similarity search on document chunks.

        Args:
            query: Search query in natural language.
            top_k: Number of results to return (default 5).
        """
        collector.tools_used.append("search_vectors")

        vector = embedding_client.embed(query)
        hits = opensearch_client.search_knn("chunk", vector, k=top_k)
        results = [
            {"score": round(h.get("_score", 0.0), 4), "content": h.get("content", h.get("text", ""))[:300]}
            for h in hits
        ]
        collector.executed_queries.append(
            f"[Vector kNN] index='chunk', query='{query[:80]}', k={top_k}"
        )
        collector.tool_calls.append({
            "tool": "search_vectors",
            "input": {"query": query, "top_k": top_k},
            "output_count": len(results),
        })

        if not results:
            return "벡터 검색 결과가 없습니다."

        lines = [f"벡터 검색 결과 ({len(results)}건):"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. [score={r['score']}] {r['content']}")
        return "\n".join(lines)

    # ── search_keywords ────────────────────────────────────────────────

    @tool(
        name="search_keywords",
        description=(
            "OpenSearch BM25 키워드 검색으로 문서 청크를 검색합니다. "
            "정확한 용어나 고유명사를 찾을 때 벡터 검색보다 효과적입니다."
        ),
    )
    def search_keywords_tool(query: str, top_k: int = 10) -> str:
        """BM25 keyword search on document chunks.

        Args:
            query: Search query with keywords.
            top_k: Number of results to return (default 10).
        """
        collector.tools_used.append("search_keywords")

        hits = opensearch_client.search_text("chunk", query, size=top_k)
        results = [
            {"score": round(h.get("_score", 0.0), 4), "content": h.get("content", h.get("text", ""))[:300]}
            for h in hits
        ]
        collector.executed_queries.append(
            f"[BM25 Keyword] index='chunk', query='{query[:80]}', size={top_k}"
        )
        collector.tool_calls.append({
            "tool": "search_keywords",
            "input": {"query": query, "top_k": top_k},
            "output_count": len(results),
        })

        if not results:
            return "키워드 검색 결과가 없습니다."

        lines = [f"키워드 검색 결과 ({len(results)}건):"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. [score={r['score']}] {r['content']}")
        return "\n".join(lines)

    return [query_rdb_tool, traverse_graph_tool, search_vectors_tool, search_keywords_tool], collector
