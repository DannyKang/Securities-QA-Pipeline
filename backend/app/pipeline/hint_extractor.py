"""Tier 1 – Lightweight keyword-based signal extraction.

Produces SQL / Vector / Graph hint scores as auxiliary signals
for the Semantic Router and LLM Judge.  This is NOT a final
decision maker – just a fast (<1 ms) feature generator.
"""

from __future__ import annotations

from pydantic import BaseModel


class HintResult(BaseModel):
    sql_score: int = 0
    vector_score: int = 0
    graph_score: int = 0


# Keyword lists – order does not matter; lowercase matching is used.
SQL_HINTS: list[str] = [
    "얼마", "몇 개", "상위", "하위", "이하", "이상",
    "비교", "정렬", "총보수", "aum", "수익률", "기준가",
    "수수료", "보수", "비용", "nav", "배당", "분배금",
    "설정일", "운용보수", "규모",
]

VECTOR_HINTS: list[str] = [
    "설명서", "문장", "요약", "리스크", "근거",
    "찾아줘", "설명", "투자 포인트", "전략", "분석",
    "위험", "투자설명", "특징", "포인트",
]

GRAPH_HINTS: list[str] = [
    "관계", "연결", "유사", "관련", "경로", "추적",
    "영향", "지수", "운용사", "벤치마크", "구조",
    "연관", "네트워크", "그래프",
]


class HintExtractor:
    """Lightweight keyword-based signal extraction (Tier 1)."""

    def extract(self, query: str) -> HintResult:
        lower = query.lower()
        return HintResult(
            sql_score=sum(1 for k in SQL_HINTS if k in lower),
            vector_score=sum(1 for k in VECTOR_HINTS if k in lower),
            graph_score=sum(1 for k in GRAPH_HINTS if k in lower),
        )
