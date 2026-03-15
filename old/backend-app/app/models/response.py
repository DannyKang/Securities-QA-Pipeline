"""Response models for Unit 3: Multi-Agent Orchestration."""

from __future__ import annotations

from pydantic import BaseModel

from app.models.traversal import Subgraph, SubgraphNode, TraversalEvent
from app.models.validation import HallucinationResult
from app.models.security import RbacScope


class StageEvent(BaseModel):
    stage: str
    status: str  # "start" | "pass" | "fail" | "skip"
    ms: int = 0
    detail: str = ""


class SourceReference(BaseModel):
    node_id: str
    node_type: str
    text: str
    page: str = ""
    confidence: float = 0.0


class OrchestratorResult(BaseModel):
    answer: str
    sources: list[SourceReference] = []
    subgraph: Subgraph
    stage_events: list[StageEvent] = []
    traversal_events: list[TraversalEvent] = []
    agents_used: list[str] = []
    topo_faithfulness: float = 0.0
    # Unit 5 추가
    hallucination_result: HallucinationResult | None = None
    query_source: str = "template"
    # Unit 6 추가
    rbac_scope: RbacScope | None = None
