"""Template and Schema Violation models for Unit 4: Text-to-Query Engine."""

from enum import Enum

from pydantic import BaseModel


class GremlinTemplate(BaseModel):
    id: str
    description: str
    intent_type: str
    gremlin: str
    params: list[str]
    max_depth: int = 2
    complexity: str = "simple"
    target_node_types: list[str] = []


class TemplateExecution(BaseModel):
    template_id: str
    gremlin_query: str
    params: dict[str, str] = {}
    max_depth: int = 2
    entry_node_ids: list[str] = []


class ChainResult(BaseModel):
    executions: list[TemplateExecution]
    chain_order: list[str]


class ViolationType(str, Enum):
    INVALID_NODE_LABEL = "invalid_node_label"
    INVALID_EDGE_DIRECTION = "invalid_edge_direction"
    NAMESPACE_VIOLATION = "namespace_violation"
    INVALID_NODE_ID_FORMAT = "invalid_node_id_format"
    INVALID_STEP_FORMAT = "invalid_step_format"


class SchemaViolation(BaseModel):
    violation_type: ViolationType
    detail: str
    suggestion: str


class ValidationResult(BaseModel):
    valid: bool
    violations: list[SchemaViolation] = []
    validated_query: str = ""
