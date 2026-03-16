"""ETF domain agent – Strands Agent SDK with autonomous tool selection."""

from __future__ import annotations

import json
import logging
from typing import Any

from strands import Agent

from app.agents.tools.tool_factory import ResultCollector, create_tools
from app.models.graph import Subgraph, SubgraphEdge, SubgraphNode
from app.models.intent import Intent, RetrievalPlan
from app.models.search import FusedResult, RdbRecord

logger = logging.getLogger(__name__)

ETF_SYSTEM_PROMPT = """당신은 ETF(상장지수펀드) 전문 분석 에이전트입니다.
사용자 질의에 대해 제공된 도구를 활용하여 정확한 정보를 수집합니다.

## 데이터 소스 우선순위
1. **RDB** (Source of Truth): 수수료, 수익률, 기준가, 배당 등 정형 데이터는 반드시 query_rdb를 먼저 호출합니다.
2. **Graph DB**: 투자전략, 섹터 구성, 엔티티 간 관계 등 구조적 정보는 traverse_graph로 탐색합니다.
3. **Vector DB**: 투자설명서 등 비정형 문서에서 관련 정보가 필요하면 search_vectors를 사용합니다.
4. **Keyword**: 정확한 용어/고유명사 검색이 필요하면 search_keywords를 사용합니다.

## 도구 선택 가이드라인
- 수수료/비용 질문 → query_rdb (fields 비워두기, 기본 product 정보에 포함)
- 수익률/성과 질문 → query_rdb (fields="performance")
- 기준가/NAV 질문 → query_rdb (fields="daily_price")
- 배당/분배금 질문 → query_rdb (fields="distributions")
- 보유종목 질문 → query_rdb (fields="holdings")
- 투자전략/섹터/관계 질문 → traverse_graph
- 비교 질문 → query_rdb 여러 번 + traverse_graph
- 일반 정보/문서 질문 → search_vectors 또는 search_keywords

## 중요 규칙
- RDB 데이터와 다른 소스 데이터가 충돌하면 RDB 데이터를 우선합니다.
- 정보가 충분하면 불필요한 도구 호출을 하지 마세요.
- 수집한 정보를 구조화하여 요약합니다.
- 반드시 한국어로 응답합니다."""


class AgentResult:
    """Container for agent execution results."""

    def __init__(self) -> None:
        self.agent_type: str = "etf"
        self.subgraph: Subgraph = Subgraph()
        self.rdb_data: list[RdbRecord] = []
        self.tools_used: list[str] = []
        self.tool_calls: list[dict[str, Any]] = []
        self.executed_queries: list[str] = []
        self.error: str | None = None


class EtfAgent:
    """ETF domain agent powered by AWS Strands Agents SDK.

    The agent autonomously selects which tools to use based on the query intent.
    """

    def __init__(self, rdb, neptune, opensearch, embedding, model_id: str) -> None:
        self._tools, self._collector = create_tools(rdb, neptune, opensearch, embedding)
        self._model_id = model_id

    def process(self, intent: Intent, fused: FusedResult) -> AgentResult:
        result = AgentResult()
        self._collector.reset()

        try:
            prompt = self._build_prompt(intent, fused)

            agent = Agent(
                model=self._model_id,
                system_prompt=ETF_SYSTEM_PROMPT,
                tools=self._tools,
                callback_handler=None,
            )
            agent_response = agent(prompt)
            logger.info(
                "Strands Agent completed: tools_used=%s",
                self._collector.tools_used,
            )

            # Collect structured results from the shared collector
            result.tools_used = list(self._collector.tools_used)
            result.tool_calls = list(self._collector.tool_calls)
            result.executed_queries = list(self._collector.executed_queries)

            # Build subgraph from collected nodes/edges
            nodes = [
                SubgraphNode(
                    node_id=n["node_id"],
                    labels=n.get("labels", []),
                    properties=n.get("properties", {}),
                )
                for n in self._collector.subgraph_nodes
            ]
            edges = [
                SubgraphEdge(
                    edge_id=e["edge_id"],
                    edge_type=e["edge_type"],
                    source_id=e["source_id"],
                    target_id=e["target_id"],
                )
                for e in self._collector.subgraph_edges
            ]
            result.subgraph = Subgraph(nodes=nodes, edges=edges)

            # Build RDB records
            for rec in self._collector.rdb_data:
                result.rdb_data.append(
                    RdbRecord(source_table=rec["source_table"], data=rec["data"])
                )

        except Exception as e:
            logger.exception("EtfAgent Strands error")
            result.error = str(e)

        return result

    @staticmethod
    def _build_prompt(intent: Intent, fused: FusedResult) -> str:
        """Build the user prompt that guides the agent's tool selection."""
        lines = [
            f"## 사용자 질의 분석",
            f"- 원본 질의: {intent.original_query}",
            f"- 의도 유형: {intent.type}",
            f"- 검색 계획: {intent.retrieval_plan.value}",
            f"- 복잡도: {intent.complexity}",
        ]

        # Include routing decision for tool selection guidance
        rd = intent.routing_decision
        if rd:
            lines.append(f"- 라우팅: {rd.route.value} (confidence={rd.confidence:.2f})")
            needs = rd.needs
            need_parts = []
            if needs.exact_value:
                need_parts.append("RDB 정형 데이터")
            if needs.semantic_context:
                need_parts.append("Vector 문서 검색")
            if needs.relation_traversal:
                need_parts.append("Graph 관계 탐색")
            if need_parts:
                lines.append(f"- 필요 데이터: {', '.join(need_parts)}")

        if intent.entities:
            entities_str = ", ".join(
                f"{e.name}({e.type})" for e in intent.entities
            )
            lines.append(f"- 추출된 엔티티: {entities_str}")
        else:
            lines.append("- 추출된 엔티티: 없음 (질의에서 키워드를 직접 추출하여 검색하세요)")

        # Provide search context hints
        if fused.rdb_records:
            lines.append(f"\n## 사전 검색 결과 (RDB): {len(fused.rdb_records)}건")
            for rec in fused.rdb_records[:2]:
                lines.append(f"- 테이블: {rec.source_table}")

        if fused.ranked_items:
            lines.append(f"\n## 사전 검색 결과 (텍스트): {len(fused.ranked_items)}건")
            for item in fused.ranked_items[:3]:
                lines.append(f"- [{item.source}] {item.content[:100]}")

        # Tool selection guidance based on route
        if rd:
            route = rd.route.value
            if route == "sql_only":
                tool_hint = "query_rdb만 사용하세요. Graph/Vector 검색은 불필요합니다."
            elif route == "vector_only":
                tool_hint = "search_vectors와 search_keywords를 사용하세요. RDB/Graph는 불필요합니다."
            elif route == "graph_only":
                tool_hint = "traverse_graph를 사용하세요. RDB/Vector 검색은 불필요합니다."
            elif route == "sql_then_vector":
                tool_hint = "query_rdb를 우선 사용하고, 추가 문맥이 필요하면 search_vectors를 사용하세요."
            elif route == "graph_then_vector":
                tool_hint = "traverse_graph를 우선 사용하고, 추가 문맥이 필요하면 search_vectors를 사용하세요."
            else:
                tool_hint = "적절한 도구를 사용하여 질의에 필요한 데이터를 수집하세요."
            lines.append(f"\n## 작업 지시\n{tool_hint} 수집한 데이터를 구조화하여 요약해 주세요.")
        else:
            lines.append(
                "\n## 작업 지시\n"
                "위 분석을 바탕으로 적절한 도구를 사용하여 질의에 필요한 데이터를 수집하세요. "
                "수집한 데이터를 구조화하여 요약해 주세요."
            )

        return "\n".join(lines)
