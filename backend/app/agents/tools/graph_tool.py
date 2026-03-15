"""Agent tool – Lexical Graph traversal via OpenCypher."""

from __future__ import annotations

import re
from typing import Any

from app.agents import cypher_templates as tpl

# Common filler words to strip when building search variants
_STRIP_SUFFIXES = re.compile(
    r"[\s]*(ETF|펀드|상품|증권|투자신탁)"
    r"[의를은는이가에]?"
    r"([\s]+\S*)*$",
    re.IGNORECASE,
)
_BRAND_PREFIX = re.compile(r"^(TIGER|KODEX|KBSTAR|ARIRANG|HANARO|SOL|ACE)\s+", re.IGNORECASE)


def _search_variants(name: str) -> list[str]:
    """Generate search name variants to handle space/format mismatches.

    Neptune data may store names without spaces (e.g. 'TIGERNVDA-UST커버드콜')
    while the user query has spaces ('TIGER NVDA-UST 커버드콜 ETF').
    """
    variants: list[str] = [name]

    # Strip trailing generic words (ETF, 펀드, etc.)
    stripped = _STRIP_SUFFIXES.sub("", name).strip()
    if stripped and stripped != name:
        variants.append(stripped)

    # Remove spaces (match stored names like '미래에셋TIGERNVDA-UST커버드콜')
    no_space = stripped.replace(" ", "")
    if no_space and no_space not in variants:
        variants.append(no_space)

    # Add '미래에셋' prefix variant (stored as '미래에셋TIGER...')
    if no_space and not no_space.startswith("미래에셋"):
        mirae = f"미래에셋{no_space}"
        if mirae not in variants:
            variants.append(mirae)

    # Strip brand prefix to get core product name ('NVDA-UST 커버드콜')
    core = _BRAND_PREFIX.sub("", stripped).strip()
    if core and core not in variants:
        variants.append(core)

    # Core without spaces
    core_no_space = core.replace(" ", "")
    if core_no_space and core_no_space not in variants:
        variants.append(core_no_space)

    return variants


def _format_query(template: str, params: dict[str, Any]) -> str:
    """Build a display-friendly query string with parameters substituted."""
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


def traverse_graph(
    neptune_client: Any,
    query: str,
    entity_names: list[str] | None = None,
    max_hops: int = 2,
) -> dict[str, Any]:
    """Traverse Neptune Lexical Graph.

    Strategy 1: Search entities by name -> connected chunks/sources.
    Strategy 2: Collect entities/topics from a specific source.
    """
    nodes: list[dict] = []
    edges: list[dict] = []
    executed_queries: list[str] = []

    raw_names = entity_names or [query]
    # Expand each name into multiple search variants
    names: list[str] = []
    for n in raw_names:
        names.extend(_search_variants(n))

    for name in names:
        # Entity search (only first variant to avoid duplicates)
        try:
            params = {"name": name, "limit": 10}
            executed_queries.append(_format_query(tpl.ENTITY_SEARCH, params))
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
            executed_queries.append(_format_query(tpl.ENTITY_RELATIONS, params))
            rows = neptune_client.execute(tpl.ENTITY_RELATIONS, params)
            for row in rows:
                etf = row.get("etf", {})
                related = row.get("related", {})
                rel_type = row.get("rel_type", "")

                etf_id = str(etf.get("~id", ""))
                related_id = str(related.get("~id", ""))
                etf_props = etf.get("~properties", {})
                related_props = related.get("~properties", {})

                nodes.append({
                    "node_id": etf_id,
                    "labels": etf.get("~labels", []),
                    "properties": etf_props,
                })
                nodes.append({
                    "node_id": related_id,
                    "labels": related.get("~labels", []),
                    "properties": related_props,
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
    seen_ids: set[str] = set()
    unique_nodes = []
    for n in nodes:
        if n["node_id"] and n["node_id"] not in seen_ids:
            seen_ids.add(n["node_id"])
            unique_nodes.append(n)

    return {"nodes": unique_nodes, "edges": edges, "executed_queries": executed_queries}
