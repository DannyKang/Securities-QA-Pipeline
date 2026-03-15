"""Behavior 2-1 ~ 2-4: SubgraphPruner 테스트."""

import pytest

from app.core.subgraph_pruner import SubgraphPruner
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode


def _make_node(node_id: str, node_type: str = "FUND_Generic", props: dict | None = None) -> SubgraphNode:
    return SubgraphNode(node_id=node_id, node_type=node_type, properties=props or {})


def _make_edge(eid: str, src: str, tgt: str, etype: str = "RELATES_TO") -> SubgraphEdge:
    return SubgraphEdge(edge_id=eid, edge_type=etype, source_node_id=src, target_node_id=tgt)


def _make_chain_graph(n: int) -> tuple[list[SubgraphNode], list[SubgraphEdge]]:
    """N노드 직선 체인 그래프: N0—N1—N2—...—N(n-1)."""
    nodes = [_make_node(f"N{i}") for i in range(n)]
    edges = [_make_edge(f"e{i}", f"N{i}", f"N{i+1}") for i in range(n - 1)]
    return nodes, edges


class TestPruneSkip:
    """Behavior 2-1: 80노드 이하는 프루닝 스킵."""

    def test_small_graph_returned_as_is(self):
        """80노드 이하 서브그래프 → 그대로 반환."""
        nodes = [_make_node(f"N{i}") for i in range(50)]
        edges = [_make_edge("e1", "N0", "N1")]
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg)

        assert len(result.nodes) == 50
        assert len(result.edges) == 1

    def test_exactly_80_nodes_no_prune(self):
        """정확히 80노드 → 프루닝 안 함."""
        nodes = [_make_node(f"N{i}") for i in range(80)]
        sg = Subgraph(nodes=nodes, edges=[])

        pruner = SubgraphPruner()
        result = pruner.prune(sg)

        assert len(result.nodes) == 80


class TestBFSPruning:
    """Behavior 2-2: BFS 기반 연결성 보존 프루닝."""

    def test_100_nodes_pruned_to_80(self):
        """100노드 체인 → 80노드로 축소."""
        nodes, edges = _make_chain_graph(100)
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["N0"])

        assert len(result.nodes) == 80

    def test_entry_nodes_preserved(self):
        """엔트리 노드가 결과에 포함."""
        nodes, edges = _make_chain_graph(100)
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["N0", "N1"])

        kept_ids = {n.node_id for n in result.nodes}
        assert "N0" in kept_ids
        assert "N1" in kept_ids

    def test_connectivity_preserved(self):
        """프루닝 후 그래프 연결성 유지 — BFS로 모든 노드 도달 가능."""
        nodes, edges = _make_chain_graph(100)
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["N0"])

        # BFS로 연결성 검증
        kept_ids = {n.node_id for n in result.nodes}
        adj: dict[str, set[str]] = {}
        for e in result.edges:
            adj.setdefault(e.source_node_id, set()).add(e.target_node_id)
            adj.setdefault(e.target_node_id, set()).add(e.source_node_id)

        visited: set[str] = set()
        queue = [result.nodes[0].node_id]
        visited.add(queue[0])
        while queue:
            curr = queue.pop(0)
            for neighbor in adj.get(curr, set()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        assert visited == kept_ids, "프루닝 후 그래프가 단절됨"

    def test_bridge_node_preserved(self):
        """중간 브릿지 노드가 보존되는지 확인."""
        # A—B—C 체인에서 B는 브릿지
        # A 클러스터(50) — B — C 클러스터(50) = 총 101노드
        a_nodes = [_make_node(f"A{i}") for i in range(50)]
        bridge = _make_node("BRIDGE", "FUND_Product")
        c_nodes = [_make_node(f"C{i}") for i in range(50)]

        edges = []
        # A 클러스터 내부 연결 (star from A0)
        for i in range(1, 50):
            edges.append(_make_edge(f"ea{i}", "A0", f"A{i}"))
        # A0 — BRIDGE
        edges.append(_make_edge("eab", "A0", "BRIDGE"))
        # BRIDGE — C0
        edges.append(_make_edge("ebc", "BRIDGE", "C0"))
        # C 클러스터 내부 연결 (star from C0)
        for i in range(1, 50):
            edges.append(_make_edge(f"ec{i}", "C0", f"C{i}"))

        sg = Subgraph(nodes=a_nodes + [bridge] + c_nodes, edges=edges)
        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["A0"])

        kept_ids = {n.node_id for n in result.nodes}
        assert "BRIDGE" in kept_ids, "브릿지 노드가 프루닝됨"

    def test_entry_node_ids_empty_fallback_to_hub(self):
        """TDD피드백 #3: entry_node_ids 빈 리스트 → 허브 노드(엣지 최다)가 BFS 루트."""
        # 허브 노드 HUB에 90개 연결, 나머지는 리프
        hub = _make_node("HUB", "FUND_Generic")
        leaves = [_make_node(f"L{i}") for i in range(99)]
        edges = [_make_edge(f"e{i}", "HUB", f"L{i}") for i in range(99)]
        sg = Subgraph(nodes=[hub] + leaves, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=[])

        kept_ids = {n.node_id for n in result.nodes}
        assert "HUB" in kept_ids, "허브 노드가 BFS 루트로 선택되지 않음"
        assert len(result.nodes) == 80

    def test_entry_node_ids_not_in_subgraph_fallback(self):
        """TDD피드백 #3: entry_node_ids가 서브그래프에 없는 ID → 허브 노드 폴백."""
        hub = _make_node("HUB", "FUND_Product")
        leaves = [_make_node(f"L{i}") for i in range(99)]
        edges = [_make_edge(f"e{i}", "HUB", f"L{i}") for i in range(99)]
        sg = Subgraph(nodes=[hub] + leaves, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["NONEXISTENT_ID"])

        kept_ids = {n.node_id for n in result.nodes}
        assert "HUB" in kept_ids
        assert len(result.nodes) == 80


class TestScoreNode:
    """Behavior 2-3: _score_node — 노드 중요도 점수."""

    def test_master_node_highest_score(self):
        """마스터 노드(FUND_Product) > 허브 > 리프."""
        master = _make_node("M1", "FUND_Product")
        hub = _make_node("H1", "FUND_Generic")
        leaf = _make_node("L1", "FUND_Generic")

        # 허브는 엣지 5개, 리프는 0개
        edges = [_make_edge(f"e{i}", "H1", f"X{i}") for i in range(5)]
        sg = Subgraph(
            nodes=[master, hub, leaf] + [_make_node(f"X{i}") for i in range(5)],
            edges=edges,
        )

        pruner = SubgraphPruner()
        score_master = pruner._score_node(master, sg)
        score_hub = pruner._score_node(hub, sg)
        score_leaf = pruner._score_node(leaf, sg)

        assert score_master > score_hub, "마스터 노드가 허브보다 낮은 점수"
        assert score_hub > score_leaf, "허브 노드가 리프보다 낮은 점수"

    def test_corp_macro_master_types(self):
        """CORP_Company, MACRO_Indicator도 마스터 타입."""
        corp = _make_node("C1", "CORP_Company")
        macro = _make_node("I1", "MACRO_Indicator")
        generic = _make_node("G1", "FUND_Generic")
        sg = Subgraph(nodes=[corp, macro, generic], edges=[])

        pruner = SubgraphPruner()
        assert pruner._score_node(corp, sg) > pruner._score_node(generic, sg)
        assert pruner._score_node(macro, sg) > pruner._score_node(generic, sg)


class TestEdgePreservation:
    """Behavior 2-4: 엣지 보존 — 남은 노드 사이의 엣지만."""

    def test_only_edges_between_kept_nodes(self):
        """프루닝 후 남은 노드 사이의 엣지만 포함."""
        nodes, edges = _make_chain_graph(100)
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["N0"])

        kept_ids = {n.node_id for n in result.nodes}
        for edge in result.edges:
            assert edge.source_node_id in kept_ids, f"제거된 노드의 엣지 포함: {edge.source_node_id}"
            assert edge.target_node_id in kept_ids, f"제거된 노드의 엣지 포함: {edge.target_node_id}"

    def test_pruned_node_edges_removed(self):
        """잘린 노드의 엣지는 제거."""
        nodes, edges = _make_chain_graph(100)
        sg = Subgraph(nodes=nodes, edges=edges)

        pruner = SubgraphPruner()
        result = pruner.prune(sg, entry_node_ids=["N0"])

        kept_ids = {n.node_id for n in result.nodes}
        pruned_ids = {f"N{i}" for i in range(100)} - kept_ids

        result_edge_nodes = set()
        for e in result.edges:
            result_edge_nodes.add(e.source_node_id)
            result_edge_nodes.add(e.target_node_id)

        assert pruned_ids.isdisjoint(result_edge_nodes), "프루닝된 노드가 엣지에 남아있음"
