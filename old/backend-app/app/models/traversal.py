"""Traversal models for Unit 3: Multi-Agent Orchestration."""

from pydantic import BaseModel


class SubgraphNode(BaseModel):
    node_id: str
    node_type: str
    properties: dict = {}


class SubgraphEdge(BaseModel):
    edge_id: str
    edge_type: str
    source_node_id: str
    target_node_id: str
    properties: dict = {}


class Subgraph(BaseModel):
    nodes: list[SubgraphNode] = []
    edges: list[SubgraphEdge] = []


class TraversalEvent(BaseModel):
    timestamp: float
    agent_type: str
    event_type: str  # "query_start" | "query_end" | "retry" | "fallback"
    detail: str = ""
    duration_ms: int = 0
