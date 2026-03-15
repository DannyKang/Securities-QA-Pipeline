"""Stage 4: Resolve entry nodes to master node IDs with deduplication."""

import logging

from app.models.query import SearchResult

logger = logging.getLogger("graphrag.resolve")


class EntryResolver:

    def resolve(self, search_result: SearchResult) -> SearchResult:
        master_ids: list[str] = []
        seen: set[str] = set()

        for node in search_result.entry_nodes:
            master_id = node.master_node_id if node.master_node_id else node.node_id
            if master_id not in seen:
                seen.add(master_id)
                master_ids.append(master_id)

        search_result.master_node_ids = master_ids
        return search_result
