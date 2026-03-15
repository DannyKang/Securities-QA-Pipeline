"""Subgraph models for Knowledge Graph visualization."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SubgraphNode(BaseModel):
    node_id: str
    labels: list[str] = Field(default_factory=list)
    properties: dict[str, Any] = Field(default_factory=dict)


class SubgraphEdge(BaseModel):
    edge_id: str
    edge_type: str
    source_id: str
    target_id: str
    properties: dict[str, Any] = Field(default_factory=dict)


class Subgraph(BaseModel):
    nodes: list[SubgraphNode] = Field(default_factory=list)
    edges: list[SubgraphEdge] = Field(default_factory=list)
