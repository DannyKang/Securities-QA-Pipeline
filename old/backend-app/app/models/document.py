"""Pipeline data transfer models."""

from enum import Enum
from typing import Any

from pydantic import BaseModel

from app.models.tbox import EdgeType, NodeType


class DocumentType(str, Enum):
    FUND_PROSPECTUS = "fund_prospectus"
    CREDIT_REPORT = "credit_report"
    MACRO_WEEKLY = "macro_weekly"
    FUND_MARKETING = "fund_marketing"


class QualityLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class PipelineStatus(str, Enum):
    PENDING = "pending"
    CLASSIFYING = "classifying"
    CONVERTING = "converting"
    VALIDATING = "validating"
    EXTRACTING = "extracting"
    RESOLVING = "resolving"
    LOADING_NEPTUNE = "loading_neptune"
    INDEXING_OPENSEARCH = "indexing_opensearch"
    COMPLETED = "completed"
    FAILED = "failed"


class ClassificationResult(BaseModel):
    document_type: DocumentType
    document_title: str
    page_count: int
    confidence: float
    key_evidence: list[str]


class QualityReport(BaseModel):
    quality: QualityLevel
    page_coverage_pct: float
    table_completeness_pct: float
    numerical_accuracy_pct: float
    issues: list[str]
    retry_sections: list[str]


class NodeRecord(BaseModel):
    node_id: str
    node_type: NodeType
    properties: dict[str, Any]


class EdgeRecord(BaseModel):
    edge_id: str
    edge_type: EdgeType
    source_node_id: str
    target_node_id: str
    properties: dict[str, Any]


class ExtractionResult(BaseModel):
    nodes: list[NodeRecord]
    edges: list[EdgeRecord]
    document_id: str
    document_type: DocumentType
    extraction_metadata: dict[str, Any]


class ResolutionResult(BaseModel):
    merged_node_count: int
    bridge_edges_created: int
    conflict_log: list[str]


class PipelineResult(BaseModel):
    document_id: str
    status: PipelineStatus
    classification: ClassificationResult | None = None
    quality: QualityReport | None = None
    extraction: ExtractionResult | None = None
    resolution: ResolutionResult | None = None
    neptune_node_count: int = 0
    neptune_edge_count: int = 0
    opensearch_indexed_count: int = 0
    total_duration_ms: int = 0
    error: str | None = None
