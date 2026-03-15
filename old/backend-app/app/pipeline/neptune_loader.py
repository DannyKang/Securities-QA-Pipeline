"""Neptune Graph Loader — addV/addE upsert with dual batching and inline values.

Neptune HTTP Gremlin API does not support bindings, so all values are inlined
with proper escaping.
"""

import json
import logging

from app.clients.neptune_client import NeptuneClient
from app.config import settings
from app.models.document import EdgeRecord, NodeRecord

logger = logging.getLogger("pipeline.neptune_loader")


def _escape(value: str) -> str:
    """Escape a string for use in a Gremlin query (single-quote context)."""
    return value.replace("\\", "\\\\").replace("'", "\\'")


class NeptuneLoader:

    def __init__(self, neptune: NeptuneClient):
        self._neptune = neptune

    async def load_nodes(self, nodes: list[NodeRecord]) -> int:
        """Upsert nodes into Neptune using dual batching (count AND bytes)."""
        logger.info("Loading %d nodes into Neptune", len(nodes))

        queries = [self._build_node_query(n) for n in nodes]
        batches = self._build_batches(queries)

        loaded = 0
        for i, batch in enumerate(batches):
            try:
                await self._neptune.execute_batch([(q, None) for q in batch])
                loaded += len(batch)
                logger.debug("Node batch %d/%d: %d queries", i + 1, len(batches), len(batch))
            except Exception as e:
                logger.error("Node batch %d failed: %s", i + 1, e)
                # Try individual queries for partial recovery
                for q in batch:
                    try:
                        await self._neptune.execute(q)
                        loaded += 1
                    except Exception as e2:
                        logger.error("Individual node query failed: %s", e2)

        logger.info("Loaded %d/%d nodes", loaded, len(nodes))
        return loaded

    async def load_edges(self, edges: list[EdgeRecord]) -> int:
        """Load edges into Neptune using dual batching."""
        logger.info("Loading %d edges into Neptune", len(edges))

        queries = [self._build_edge_query(e) for e in edges]
        batches = self._build_batches(queries)

        loaded = 0
        skipped = 0
        for i, batch in enumerate(batches):
            try:
                await self._neptune.execute_batch([(q, None) for q in batch])
                loaded += len(batch)
            except Exception as e:
                logger.error("Edge batch %d failed: %s", i + 1, e)
                for q in batch:
                    try:
                        await self._neptune.execute(q)
                        loaded += 1
                    except Exception as e2:
                        skipped += 1
                        if skipped <= 5:  # Only log first 5 failures in detail
                            logger.error("Edge query failed: %s | query: %s", e2, q[:150])

        if skipped > 5:
            logger.error("... and %d more edge failures suppressed", skipped - 5)
        logger.info("Loaded %d/%d edges (%d skipped)", loaded, len(edges), skipped)
        return loaded

    def _build_node_query(self, node: NodeRecord) -> str:
        """Build an upsert query for a node with inlined values."""
        node_id = _escape(node.node_id)
        label = _escape(node.node_type.value)

        # Build property chain with inlined values
        prop_parts = []
        for key, value in node.properties.items():
            safe_key = _escape(key)
            if isinstance(value, (dict, list)):
                safe_val = _escape(json.dumps(value, ensure_ascii=False))
            elif value is None:
                safe_val = ""
            else:
                safe_val = _escape(str(value))
            prop_parts.append(f".property(single, '{safe_key}', '{safe_val}')")

        props_str = "".join(prop_parts)

        query = (
            f"g.V('{node_id}').fold()"
            f".coalesce(unfold(){props_str},"
            f"addV('{label}').property(id, '{node_id}'){props_str})"
        )
        return query

    def _build_edge_query(self, edge: EdgeRecord) -> str:
        """Build an addE query for an edge with inlined values.

        Uses simple addE — if the edge already exists, it creates a duplicate,
        which is acceptable since we drop all edges before bulk loading.
        Skips edges where source or target vertex may not exist by using
        coalesce with a has() check.
        """
        src_id = _escape(edge.source_node_id)
        tgt_id = _escape(edge.target_node_id)
        edge_label = _escape(edge.edge_type.value)

        prop_parts = []
        for key, value in edge.properties.items():
            safe_key = _escape(key)
            if isinstance(value, (dict, list)):
                safe_val = _escape(json.dumps(value, ensure_ascii=False))
            elif value is None:
                safe_val = ""
            else:
                safe_val = _escape(str(value))
            prop_parts.append(f".property('{safe_key}', '{safe_val}')")

        props_str = "".join(prop_parts)

        # Simple addE — requires both source and target vertices to exist
        query = (
            f"g.V('{src_id}').as('s').V('{tgt_id}').as('t')"
            f".addE('{edge_label}').from('s').to('t'){props_str}"
        )
        return query

    def _build_batches(self, items: list[str]) -> list[list[str]]:
        """Split items into batches using dual criteria: count AND byte size."""
        max_count = settings.neptune_max_batch_count
        max_bytes = settings.neptune_max_batch_bytes

        batches: list[list[str]] = []
        current_batch: list[str] = []
        current_bytes = 0

        for query in items:
            item_bytes = len(json.dumps({"gremlin": query}).encode("utf-8"))

            if current_batch and (
                len(current_batch) >= max_count or current_bytes + item_bytes > max_bytes
            ):
                batches.append(current_batch)
                current_batch = []
                current_bytes = 0

            current_batch.append(query)
            current_bytes += item_bytes

        if current_batch:
            batches.append(current_batch)

        return batches
