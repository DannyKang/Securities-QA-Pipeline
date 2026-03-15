"""Traversal Engine — Neptune 실행 + Subgraph 추출."""

import logging
import time

from app.models.template import TemplateExecution

logger = logging.getLogger("graphrag.traversal")
from app.models.traversal import SubgraphEdge, SubgraphNode, TraversalEvent

from pydantic import BaseModel


class TraversalResult(BaseModel):
    nodes: list[SubgraphNode] = []
    edges: list[SubgraphEdge] = []
    events: list[TraversalEvent] = []


class TraversalEngine:
    """TemplateExecution 목록 실행 → SubgraphNode/Edge 추출."""

    def __init__(self, neptune):
        self._neptune = neptune

    async def traverse(self, executions: list[TemplateExecution]) -> TraversalResult:
        """TemplateExecution 목록 실행 → 중복 제거된 Subgraph 추출."""
        all_nodes: dict[str, SubgraphNode] = {}
        all_edges: dict[str, SubgraphEdge] = {}
        events: list[TraversalEvent] = []

        for execution in executions:
            try:
                raw = await self._neptune.execute(execution.gremlin_query)
                nodes, edges = self._parse_path_results(raw)
                for n in nodes:
                    if n.node_id not in all_nodes:
                        all_nodes[n.node_id] = n
                for e in edges:
                    if e.edge_id not in all_edges:
                        all_edges[e.edge_id] = e
            except Exception as ex:
                logger.error("Traversal error for %s: %s", execution.template_id, ex)
                events.append(TraversalEvent(
                    timestamp=time.time(),
                    agent_type="",
                    event_type="error",
                    detail=str(ex),
                ))

        return TraversalResult(
            nodes=list(all_nodes.values()),
            edges=list(all_edges.values()),
            events=events,
        )

    def _parse_path_results(
        self, raw: list,
    ) -> tuple[list[SubgraphNode], list[SubgraphEdge]]:
        """Neptune path().by(elementMap()) 응답 파싱.

        각 경로는 [node_map, edge_map, node_map, ...] 형태.
        node_map: T.id, T.label + properties
        edge_map: T.id, T.label + IN/OUT direction dicts
        """
        seen_nodes: dict[str, SubgraphNode] = {}
        seen_edges: dict[str, SubgraphEdge] = {}

        for path in raw:
            # g:Path may unwrap to {"labels": [...], "objects": [...]} dict
            elements = path.get("objects", []) if isinstance(path, dict) else path
            for element in elements:
                elem_id = element.get("T.id", "")
                elem_label = element.get("T.label", "")

                if "IN" in element or "OUT" in element:
                    # Edge element
                    in_ref = element.get("IN", {})
                    out_ref = element.get("OUT", {})
                    source_id = out_ref.get("T.id", "")
                    target_id = in_ref.get("T.id", "")

                    if elem_id not in seen_edges:
                        props = {
                            k: v for k, v in element.items()
                            if k not in ("T.id", "T.label", "IN", "OUT")
                        }
                        seen_edges[elem_id] = SubgraphEdge(
                            edge_id=elem_id,
                            edge_type=elem_label,
                            source_node_id=source_id,
                            target_node_id=target_id,
                            properties=props,
                        )
                else:
                    # Node element
                    if elem_id not in seen_nodes:
                        props = {
                            k: v for k, v in element.items()
                            if k not in ("T.id", "T.label")
                        }
                        seen_nodes[elem_id] = SubgraphNode(
                            node_id=elem_id,
                            node_type=elem_label,
                            properties=props,
                        )

        return list(seen_nodes.values()), list(seen_edges.values())
