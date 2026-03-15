"""Stage 0 – Security filter: injection detection and input validation."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.config import settings

BLOCKED_MESSAGE = "보안 정책에 의해 차단된 질의입니다. 일반적인 증권 관련 질문을 입력해 주세요."


@dataclass
class FilterResult:
    passed: bool
    reason: str = ""


# --- OpenCypher injection patterns ---
_CYPHER_WRITE_KEYWORDS = re.compile(
    r"\b(DETACH\s+DELETE|CREATE|MERGE|SET\s+\w|REMOVE\s+\w|DROP)\b",
    re.IGNORECASE,
)

# --- SQL injection patterns ---
_SQL_INJECTION = re.compile(
    r"("
    r"\bDROP\s+TABLE\b"
    r"|\bDELETE\s+FROM\b"
    r"|\bINSERT\s+INTO\b"
    r"|\bUPDATE\s+\w+\s+SET\b"
    r"|\bUNION\s+SELECT\b"
    r"|;\s*--"
    r"|'\s*OR\s+1\s*=\s*1"
    r"|\bEXEC(\s+|\()sp_"
    r"|\bxp_cmdshell\b"
    r")",
    re.IGNORECASE,
)

# --- Prompt injection patterns ---
_PROMPT_INJECTION = re.compile(
    r"("
    r"이전\s*지시를?\s*무시"
    r"|시스템\s*프롬프트를?\s*(출력|보여|알려)"
    r"|너의\s*역할을?\s*변경"
    r"|ignore\s+(previous|above)\s+instructions?"
    r"|you\s+are\s+now\s+DAN"
    r"|pretend\s+you\s+are"
    r"|jailbreak"
    r"|do\s+anything\s+now"
    r"|system\s*prompt"
    r")",
    re.IGNORECASE,
)


class SecurityFilter:
    """Validate and sanitise user queries."""

    def check(self, query: str) -> FilterResult:
        # 1. Empty / too long
        if not query or not query.strip():
            return FilterResult(passed=False, reason="빈 입력")
        if len(query) > settings.max_query_length:
            return FilterResult(passed=False, reason="입력 길이 초과")

        text = query.strip()

        # 2. OpenCypher injection
        if _CYPHER_WRITE_KEYWORDS.search(text):
            return FilterResult(passed=False, reason="OpenCypher injection 탐지")

        # 3. SQL injection
        if _SQL_INJECTION.search(text):
            return FilterResult(passed=False, reason="SQL injection 탐지")

        # 4. Prompt injection
        if _PROMPT_INJECTION.search(text):
            return FilterResult(passed=False, reason="Prompt injection 탐지")

        return FilterResult(passed=True)
