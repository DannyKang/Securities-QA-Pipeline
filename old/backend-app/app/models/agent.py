"""Agent models for Unit 3: Multi-Agent Orchestration."""

from enum import Enum

from pydantic import BaseModel

from app.models.intent import Intent
from app.models.traversal import Subgraph, TraversalEvent


class AgentType(str, Enum):
    FUND = "fund"
    CORP = "corp"
    MACRO = "macro"


class RelayContext(BaseModel):
    """에이전트 간 구조화된 데이터 계약."""

    passed_node_ids: list[str] = []
    reasoning: str = ""
    source_agent: str = ""


class AgentTask(BaseModel):
    """Orchestrator가 Agent에게 위임하는 작업 단위."""

    agent_type: AgentType
    intent: Intent
    entry_node_ids: list[str]
    master_node_ids: list[str]
    relay_context: RelayContext | None = None


class GremlinQueryInfo(BaseModel):
    """에이전트가 실행한 Gremlin 쿼리 정보."""

    template_id: str = ""
    gremlin_query: str = ""
    query_source: str = ""  # template, comprehensive_fallback, dynamic_validated, etc.
    entry_node_ids: list[str] = []
    target_node_types: list[str] = []


class AgentResult(BaseModel):
    """Agent가 반환하는 처리 결과."""

    agent_type: AgentType
    subgraph: Subgraph
    traversal_events: list[TraversalEvent] = []
    query_source: str = "template"
    retry_count: int = 0
    relay_context: RelayContext | None = None
    error: str | None = None
    gremlin_queries: list[GremlinQueryInfo] = []
