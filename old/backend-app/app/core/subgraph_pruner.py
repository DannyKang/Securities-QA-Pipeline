"""SubgraphPruner for Unit 5: BFS 기반 연결성 보존 프루닝."""

from collections import deque

from app.models.traversal import Subgraph, SubgraphNode


class SubgraphPruner:
    MAX_NODES = 80

    def prune(
        self,
        subgraph: Subgraph,
        entry_node_ids: list[str] | None = None,
    ) -> Subgraph:
        if len(subgraph.nodes) <= self.MAX_NODES:
            return subgraph

        adjacency = self._build_adjacency(subgraph)

        # BFS 시작점 결정
        seed_ids = self._resolve_seeds(subgraph, adjacency, entry_node_ids)

        kept_ids = self._bfs_sample(subgraph, adjacency, seed_ids)

        kept_nodes = [n for n in subgraph.nodes if n.node_id in kept_ids]
        kept_edges = [
            e for e in subgraph.edges
            if e.source_node_id in kept_ids and e.target_node_id in kept_ids
        ]
        return Subgraph(nodes=kept_nodes, edges=kept_edges)

    def _resolve_seeds(
        self,
        subgraph: Subgraph,
        adjacency: dict[str, list[str]],
        entry_node_ids: list[str] | None,
    ) -> list[str]:
        """BFS 시드 노드 결정 — 피드백 #3: 허브 노드 폴백."""
        node_ids = {n.node_id for n in subgraph.nodes}

        # 1) entry_node_ids 중 실제 존재하는 것만
        if entry_node_ids:
            valid = [nid for nid in entry_node_ids if nid in node_ids]
            if valid:
                return valid

        # 2) 마스터 노드 타입 검색
        master_types = {"FUND_Product", "CORP_Company", "MACRO_Indicator"}
        masters = [n.node_id for n in subgraph.nodes if n.node_type in master_types]
        if masters:
            return masters

        # 3) 폴백: 가장 엣지가 많은 허브 노드
        if subgraph.nodes:
            best_id = max(
                (n.node_id for n in subgraph.nodes),
                key=lambda nid: len(adjacency.get(nid, [])),
            )
            return [best_id]

        return []

    def _bfs_sample(
        self,
        subgraph: Subgraph,
        adjacency: dict[str, list[str]],
        seed_ids: list[str],
    ) -> set[str]:
        node_map = {n.node_id: n for n in subgraph.nodes}
        visited: set[str] = set()
        queue: deque[str] = deque()

        for sid in seed_ids:
            if sid in node_map and sid not in visited:
                visited.add(sid)
                queue.append(sid)
                if len(visited) >= self.MAX_NODES:
                    return visited

        while queue and len(visited) < self.MAX_NODES:
            current = queue.popleft()
            neighbors = adjacency.get(current, [])
            scored = []
            for nid in neighbors:
                if nid not in visited and nid in node_map:
                    score = self._score_node(node_map[nid], subgraph)
                    scored.append((nid, score))
            scored.sort(key=lambda x: x[1], reverse=True)

            for nid, _ in scored:
                if len(visited) >= self.MAX_NODES:
                    break
                visited.add(nid)
                queue.append(nid)

        return visited

    @staticmethod
    def _build_adjacency(subgraph: Subgraph) -> dict[str, list[str]]:
        adj: dict[str, list[str]] = {}
        for edge in subgraph.edges:
            adj.setdefault(edge.source_node_id, []).append(edge.target_node_id)
            adj.setdefault(edge.target_node_id, []).append(edge.source_node_id)
        return adj

    @staticmethod
    def _score_node(node: SubgraphNode, subgraph: Subgraph) -> float:
        score = 0.0
        master_types = {"FUND_Product", "CORP_Company", "MACRO_Indicator"}
        if node.node_type in master_types:
            score += 0.5
        edge_count = sum(
            1 for e in subgraph.edges
            if e.source_node_id == node.node_id or e.target_node_id == node.node_id
        )
        score += min(edge_count * 0.1, 0.3)
        prop_count = len(node.properties)
        score += min(prop_count * 0.02, 0.2)
        return score
