"""Query Generator — LLM 동적 Gremlin 쿼리 생성 + Self-Healing."""

import re

from app.core.schema_validator import SchemaValidator
from app.core.template_router import escape_gremlin_param
from app.models.intent import DOMAIN_NODE_TYPES, Intent
from app.models.template import SchemaViolation
from app.models.tbox import EDGE_DEFINITIONS, EdgeType


class QueryGenerator:
    """T-Box 컨텍스트 기반 LLM 동적 Gremlin 쿼리 생성기."""

    def __init__(self, bedrock):
        self._bedrock = bedrock

    async def generate(
        self,
        query: str,
        intent: Intent,
        master_node_ids: list[str],
        agent_namespace: str,
        schema_violations: list[SchemaViolation] | None = None,
    ) -> str:
        """T-Box 컨텍스트 + 피드백을 포함한 Gremlin 쿼리 생성."""
        prompt = self._build_prompt(
            query, intent, master_node_ids, agent_namespace, schema_violations,
        )
        response = await self._bedrock.invoke(prompt)
        return self._extract_gremlin(response)

    async def generate_with_healing(
        self,
        query: str,
        intent: Intent,
        master_node_ids: list[str],
        agent_namespace: str,
        validator: SchemaValidator,
        max_retries: int = 2,
    ) -> tuple[str, str]:
        """Self-Healing: 생성 → 검증 → 실패 시 피드백 주입 → 재생성.

        Returns: (validated_query, query_source)
        query_source: "dynamic_validated" | "dynamic_unvalidated"
        """
        violations = None
        gremlin = ""
        for _ in range(max_retries):
            gremlin = await self.generate(
                query, intent, master_node_ids, agent_namespace, violations,
            )
            result = validator.validate(gremlin, agent_namespace)
            if result.valid:
                return (result.validated_query, "dynamic_validated")
            violations = result.violations

        return (gremlin, "dynamic_unvalidated")

    @staticmethod
    def format_master_ids(master_node_ids: list[str]) -> str:
        """다중 Entry Node를 g.V() 바인딩 형태로 전처리."""
        return ", ".join(
            f"'{escape_gremlin_param(nid)}'" for nid in master_node_ids
        )

    def _build_prompt(
        self,
        query: str,
        intent: Intent,
        master_node_ids: list[str],
        agent_namespace: str,
        schema_violations: list[SchemaViolation] | None = None,
    ) -> str:
        """T-Box 컨텍스트 + 피드백 프롬프트 조립."""
        # 네임스페이스별 노드 타입
        node_types = DOMAIN_NODE_TYPES.get(agent_namespace, [])
        node_types_str = ", ".join(node_types)

        # 네임스페이스별 엣지 타입
        edge_lines = []
        for edge_type, (src, tgt) in EDGE_DEFINITIONS.items():
            if src.value.startswith(agent_namespace) or tgt.value.startswith(agent_namespace):
                edge_lines.append(
                    f"  {edge_type.value}: {src.value} → {tgt.value}"
                )
        edges_str = "\n".join(edge_lines)

        # Entry Node 문자열
        master_ids_str = self.format_master_ids(master_node_ids)

        prompt = f"""You are a Gremlin query generator for Amazon Neptune.

## Schema (T-Box v2)
Node Types: {node_types_str}
Edge Types:
{edges_str}

## Rules
1. Use only node labels defined in the schema
2. Follow edge directions exactly as defined
3. Stay within the {agent_namespace} namespace
4. Node IDs follow format: {{NodeType}}#{{suffix}}
5. MUST use explicit Step format: outE().inV() or inE().outV(). Never use shorthand out(), in(), both() steps.
6. For multiple entry nodes, use g.V({master_ids_str}) format.

## User Query
{query}

## Intent
{intent.type.value} (domains: {', '.join(intent.domains)})

## Entry Nodes
{master_ids_str}
"""

        if schema_violations:
            prompt += "\n## Previous Attempt Failed - Fix These Violations:\n"
            for v in schema_violations:
                prompt += f"- {v.violation_type.value}: {v.detail}\n"
                prompt += f"  Suggestion: {v.suggestion}\n"

        prompt += "\nGenerate a valid Gremlin query:"
        return prompt

    @staticmethod
    def _extract_gremlin(response: str) -> str:
        """LLM 응답에서 Gremlin 쿼리 추출."""
        # ```gremlin ... ``` 또는 ``` ... ``` 패턴
        match = re.search(r"```(?:gremlin)?\s*\n(.+?)\n```", response, re.DOTALL)
        if match:
            return match.group(1).strip()
        return response.strip()
