"""Stage 7 – Context refinement: merge, RDB-priority dedup, and pruning."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.agents.etf_agent import AgentResult
from app.models.graph import Subgraph, SubgraphEdge, SubgraphNode
from app.models.intent import Intent
from app.models.search import FusedResult, RdbRecord

logger = logging.getLogger(__name__)

# Korean particle pattern for keyword matching
_PARTICLES = re.compile(r"(에서|으로|에게|한테|부터|까지|의|를|을|이|가|은|는|에|로|와|과|도|만)$")

MAX_NODES = 80
MAX_CHUNKS = 15


class RefinedContext:
    def __init__(self) -> None:
        self.rdb_data: list[RdbRecord] = []
        self.subgraph: Subgraph = Subgraph()
        self.text_chunks: list[str] = []
        self.conflicts_resolved: list[dict[str, Any]] = []
        self.context_size: dict[str, int] = {}


class ContextRefiner:
    """Merge agent results + search results, deduplicate, apply RDB priority, prune."""

    def refine(
        self,
        agent_results: list[AgentResult],
        fused: FusedResult,
        intent: Intent,
    ) -> RefinedContext:
        ctx = RefinedContext()

        # 1. Merge RDB data (always kept)
        rdb_set: set[str] = set()
        for ar in agent_results:
            for rec in ar.rdb_data:
                key = f"{rec.source_table}:{rec.data.get('ksd_fund_code', '')}"
                if key not in rdb_set:
                    rdb_set.add(key)
                    ctx.rdb_data.append(rec)
        for rec in fused.rdb_records:
            key = f"{rec.source_table}:{rec.data.get('ksd_fund_code', '')}"
            if key not in rdb_set:
                rdb_set.add(key)
                ctx.rdb_data.append(rec)

        # 2. Merge subgraphs (node-id dedup)
        all_nodes: dict[str, SubgraphNode] = {}
        all_edges: list[SubgraphEdge] = []
        for ar in agent_results:
            for node in ar.subgraph.nodes:
                if node.node_id not in all_nodes:
                    all_nodes[node.node_id] = node
            all_edges.extend(ar.subgraph.edges)

        # 3. Collect text chunks from search hits
        seen_chunks: set[str] = set()
        for hit in fused.ranked_items:
            if hit.content and hit.content not in seen_chunks:
                seen_chunks.add(hit.content)
                ctx.text_chunks.append(hit.content)

        # 4. Prune nodes to limit
        entity_names = {e.name.lower() for e in intent.entities}
        entity_names_clean = {_PARTICLES.sub("", n) for n in entity_names}

        def node_priority(node: SubgraphNode) -> int:
            name = (node.properties.get("value") or node.properties.get("name") or "").lower()
            clean_name = _PARTICLES.sub("", name)
            if clean_name in entity_names_clean or name in entity_names:
                return 0  # highest priority
            if any(en in clean_name for en in entity_names_clean):
                return 1
            return 2

        sorted_nodes = sorted(all_nodes.values(), key=node_priority)
        kept_nodes = sorted_nodes[:MAX_NODES]
        kept_ids = {n.node_id for n in kept_nodes}

        # 5. Keep only edges whose endpoints both survive
        kept_edges = [
            e for e in all_edges
            if e.source_id in kept_ids and e.target_id in kept_ids
        ]

        ctx.subgraph = Subgraph(nodes=kept_nodes, edges=kept_edges)

        # 6. Prune text chunks
        ctx.text_chunks = ctx.text_chunks[:MAX_CHUNKS]

        # 7. Context size summary
        ctx.context_size = {
            "nodes": len(kept_nodes),
            "edges": len(kept_edges),
            "chunks": len(ctx.text_chunks),
            "rdb_records": len(ctx.rdb_data),
        }

        return ctx
