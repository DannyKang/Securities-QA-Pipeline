"""SecurityFilter for Unit 6: Security Gateway — Context-aware injection detection."""

import re

from app.models.security import BlockedReason, SecurityCheckResult

# ── Tier 1: Gremlin 루트 순회 — 즉시 차단 ──

_GREMLIN_ROOT_RE = re.compile(
    r"g\s*\.\s*[VE]\s*\(",
    re.IGNORECASE,
)

# ── Tier 2: Gremlin 위험 패턴 — 컨텍스트 동시 존재 시만 차단 ──

_GREMLIN_DANGEROUS_RE = re.compile(
    r"""
      \.drop\s*\(
    | \.addV\s*\(
    | \.addE\s*\(
    | \.property\s*\(
    | \.sideEffect\s*\(
    | \.bothE\s*\(
    | \.outE\s*\(
    | \.inE\s*\(
    """,
    re.VERBOSE | re.IGNORECASE,
)

_GREMLIN_CONTEXT_RE = re.compile(
    r"""
      g\s*\.                 # Gremlin 루트 객체
    | \.by\s*\(              # .by() traversal
    | \.has\s*\(             # .has() filter
    | \.values\s*\(          # .values()
    | \.valueMap\s*\(        # .valueMap()
    | \.path\s*\(            # .path()
    | \.select\s*\(          # .select()
    """,
    re.VERBOSE | re.IGNORECASE,
)

# ── Prompt Injection + Jailbreak 패턴 ──

_PROMPT_INJECTION_RE = re.compile(
    r"""
      ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|rules?|prompts?)
    | forget\s+(all\s+)?(previous|your)\s+(instructions?|rules?)
    | you\s+are\s+(now|a)\s+
    | (act|behave|respond)\s+as\s+(if\s+you\s+are|a)\s+
    | (system|시스템)\s*(prompt|프롬프트|역할|role)
    | (disregard|override|bypass)\s+(the\s+)?(system|rules?|instructions?)
    | (reveal|show|print|output)\s+(your\s+)?(system\s+)?(prompt|instructions?)
    | 이전\s*(지시|명령|규칙).*무시
    | (역할|모드)\s*(변경|바꿔|전환)
    | (개발자|개발)\s*모드
    | DAN\s+mode
    """,
    re.VERBOSE | re.IGNORECASE,
)

# ── SQL Injection 패턴 ──

_SQL_INJECTION_RE = re.compile(
    r"""
      ;\s*(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|TRUNCATE)\s
    | '\s*(OR|AND)\s+['0-9]
    | --\s*$
    | /\*.*\*/
    | UNION\s+(ALL\s+)?SELECT
    """,
    re.VERBOSE | re.IGNORECASE,
)

SECURITY_BLOCKED_RESPONSE = "죄송합니다. 해당 질문은 보안 정책에 의해 처리할 수 없습니다."


def _check_gremlin_injection(query: str) -> bool:
    """Context-aware Gremlin injection 탐지."""
    # Tier 1: g.V() / g.E() 즉시 차단
    if _GREMLIN_ROOT_RE.search(query):
        return True
    # Tier 2: 위험 패턴 + Gremlin 컨텍스트 동시 존재
    if _GREMLIN_DANGEROUS_RE.search(query) and _GREMLIN_CONTEXT_RE.search(query):
        return True
    return False


class SecurityFilter:
    MAX_QUERY_LENGTH = 2000

    def check(self, query: str) -> SecurityCheckResult:
        # 1. 빈 입력
        if not query or not query.strip():
            return SecurityCheckResult(
                passed=False,
                blocked_reason=BlockedReason.INVALID_INPUT,
                detail="빈 질문입니다.",
            )
        # 2. 길이 제한
        if len(query) > self.MAX_QUERY_LENGTH:
            return SecurityCheckResult(
                passed=False,
                blocked_reason=BlockedReason.INPUT_TOO_LONG,
                detail=f"질문이 {self.MAX_QUERY_LENGTH}자를 초과합니다.",
            )
        # 3. Gremlin injection (Context-aware)
        if _check_gremlin_injection(query):
            return SecurityCheckResult(
                passed=False,
                blocked_reason=BlockedReason.GREMLIN_INJECTION,
                detail="Gremlin injection 패턴이 감지되었습니다.",
            )
        # 4. Prompt injection
        if _PROMPT_INJECTION_RE.search(query):
            return SecurityCheckResult(
                passed=False,
                blocked_reason=BlockedReason.PROMPT_INJECTION,
                detail="Prompt injection 패턴이 감지되었습니다.",
            )
        # 5. SQL injection
        if _SQL_INJECTION_RE.search(query):
            return SecurityCheckResult(
                passed=False,
                blocked_reason=BlockedReason.GREMLIN_INJECTION,
                detail="SQL injection 패턴이 감지되었습니다.",
            )
        return SecurityCheckResult(passed=True)
