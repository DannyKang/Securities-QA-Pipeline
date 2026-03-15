"""Security models for Unit 6: Security Gateway."""

from enum import Enum

from pydantic import BaseModel


class BlockedReason(str, Enum):
    GREMLIN_INJECTION = "gremlin_injection"
    PROMPT_INJECTION = "prompt_injection"
    INPUT_TOO_LONG = "input_too_long"
    INVALID_INPUT = "invalid_input"


class SecurityCheckResult(BaseModel):
    passed: bool
    blocked_reason: BlockedReason | None = None
    detail: str = ""


class RbacScope(BaseModel):
    """페르소나별 접근 가능 노드 타입 + 기능 권한."""

    accessible_node_types: list[str]
    accessible_domains: list[str] = []
    can_view_trace: bool = False
    can_view_sources: bool = True


class Persona(str, Enum):
    ANALYST = "analyst"
    INVESTOR = "investor"
    COMPLIANCE = "compliance"
    PRESENTER = "presenter"
