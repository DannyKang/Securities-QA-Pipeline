"""Pipeline event and response models."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.models.graph import Subgraph


class StageEvent(BaseModel):
    stage: str
    status: str  # done | blocked | fail | active
    ms: int = 0
    detail: Optional[str] = None
    evidence: Optional[dict[str, Any]] = None


class SourceReference(BaseModel):
    source_type: str  # rdb | graph | vector
    node_id: Optional[str] = None
    table_name: Optional[str] = None
    text: str = ""
    confidence: Optional[float] = None


class PipelineResult(BaseModel):
    answer: str = ""
    sources: list[SourceReference] = Field(default_factory=list)
    subgraph: Subgraph = Field(default_factory=Subgraph)
    stage_events: list[StageEvent] = Field(default_factory=list)
    data_sources_used: list[str] = Field(default_factory=list)
