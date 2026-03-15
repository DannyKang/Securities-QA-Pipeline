"""Behavior 1-2: Traversal 모델 — SubgraphNode, SubgraphEdge, Subgraph, TraversalEvent 검증."""

import time

from app.models.traversal import SubgraphEdge, SubgraphNode, Subgraph, TraversalEvent


class TestSubgraphNode:
    """SubgraphNode 생성 및 필드 검증."""

    def test_create_with_required_fields(self):
        node = SubgraphNode(node_id="FUND_Product#1", node_type="FUND_Product")
        assert node.node_id == "FUND_Product#1"
        assert node.node_type == "FUND_Product"

    def test_default_properties_empty_dict(self):
        node = SubgraphNode(node_id="n1", node_type="t1")
        assert node.properties == {}

    def test_properties_stored(self):
        node = SubgraphNode(
            node_id="CORP_Company#1",
            node_type="CORP_Company",
            properties={"name": "대한항공", "sector": "항공"},
        )
        assert node.properties["name"] == "대한항공"


class TestSubgraphEdge:
    """SubgraphEdge 생성 및 필드 검증."""

    def test_create_with_required_fields(self):
        edge = SubgraphEdge(
            edge_id="e1",
            edge_type="HAS_FEE",
            source_node_id="FUND_Product#1",
            target_node_id="FUND_Fee#1_001",
        )
        assert edge.edge_id == "e1"
        assert edge.edge_type == "HAS_FEE"
        assert edge.source_node_id == "FUND_Product#1"
        assert edge.target_node_id == "FUND_Fee#1_001"

    def test_default_properties_empty_dict(self):
        edge = SubgraphEdge(
            edge_id="e1", edge_type="t", source_node_id="s", target_node_id="t",
        )
        assert edge.properties == {}


class TestSubgraph:
    """Subgraph 생성 및 nodes+edges 검증."""

    def test_empty_subgraph_defaults(self):
        sg = Subgraph()
        assert sg.nodes == []
        assert sg.edges == []

    def test_subgraph_with_nodes_and_edges(self):
        nodes = [SubgraphNode(node_id="n1", node_type="t1")]
        edges = [SubgraphEdge(edge_id="e1", edge_type="et", source_node_id="n1", target_node_id="n2")]
        sg = Subgraph(nodes=nodes, edges=edges)
        assert len(sg.nodes) == 1
        assert len(sg.edges) == 1
        assert sg.nodes[0].node_id == "n1"


class TestTraversalEvent:
    """TraversalEvent 생성 검증."""

    def test_create_traversal_event(self):
        ts = time.time()
        ev = TraversalEvent(
            timestamp=ts,
            agent_type="fund",
            event_type="query_start",
        )
        assert ev.timestamp == ts
        assert ev.agent_type == "fund"
        assert ev.event_type == "query_start"

    def test_default_fields(self):
        ev = TraversalEvent(timestamp=0.0, agent_type="corp", event_type="query_end")
        assert ev.detail == ""
        assert ev.duration_ms == 0

    def test_with_detail_and_duration(self):
        ev = TraversalEvent(
            timestamp=1.0,
            agent_type="macro",
            event_type="retry",
            detail="Neptune timeout",
            duration_ms=1500,
        )
        assert ev.detail == "Neptune timeout"
        assert ev.duration_ms == 1500
