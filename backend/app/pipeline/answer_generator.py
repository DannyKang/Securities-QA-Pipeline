"""Stage 8 – LLM answer generation with RDB Source-of-Truth emphasis."""

from __future__ import annotations

import logging
import re
from typing import Any, AsyncGenerator

from app.clients.bedrock_client import BedrockClient
from app.models.intent import Intent
from app.pipeline.context_refiner import RefinedContext

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
당신은 증권 상품 전문 분석가입니다.
아래 컨텍스트 데이터에 근거하여 사용자 질문에 한국어로 답변하세요.

규칙:
1. "마스터 데이터 (Source of Truth)" 섹션의 수치는 반드시 정확하게 인용하세요.
2. 컨텍스트에 없는 정보는 추측하지 마세요.
3. 답변에 사용한 데이터의 출처를 [출처: RDB/마스터데이터], [출처: 투자설명서] 등으로 표시하세요.
4. 표(Table)를 활용하여 수치 데이터를 정리하세요.
5. 간결하고 명확하게 답변하세요."""

_CITE_TAG = re.compile(r"<<CITE:.*?>>")

ERROR_MESSAGE = "죄송합니다. 답변 생성 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."


class AnswerGenerator:
    def __init__(self, bedrock: BedrockClient) -> None:
        self._bedrock = bedrock

    async def generate(
        self,
        refined: RefinedContext,
        intent: Intent,
        query: str,
    ) -> AsyncGenerator[str, None]:
        context_text = self._serialize_context(refined, intent)

        messages = [
            {
                "role": "user",
                "content": f"## 컨텍스트\n{context_text}\n\n## 질문\n{query}",
            }
        ]

        try:
            async for token in self._bedrock.invoke_stream(
                messages=messages,
                system=SYSTEM_PROMPT,
            ):
                # Strip LLM citation tags
                clean = _CITE_TAG.sub("", token)
                if clean:
                    yield clean
        except Exception:
            logger.exception("Answer generation failed")
            yield ERROR_MESSAGE

    # ------------------------------------------------------------------

    @staticmethod
    def _serialize_context(refined: RefinedContext, intent: Intent) -> str:
        parts: list[str] = []

        # RDB data (Source of Truth) – always at top
        if refined.rdb_data:
            parts.append("### 마스터 데이터 (Source of Truth)")
            for rec in refined.rdb_data:
                parts.append(f"[{rec.source_table}]")
                for k, v in rec.data.items():
                    if k in ("created_at", "updated_at", "raw_data", "id"):
                        continue
                    sv = str(v)
                    if len(sv) > 500:
                        sv = sv[:500] + "…"
                    parts.append(f"  {k}: {sv}")

        # Graph data
        if refined.subgraph.nodes:
            parts.append("\n### 그래프 데이터 (Knowledge Graph)")
            # Build node_id -> display name map for edge resolution
            node_map: dict[str, str] = {}
            for node in refined.subgraph.nodes:
                display = (
                    node.properties.get("value")
                    or node.properties.get("name")
                    or node.node_id
                )
                node_map[node.node_id] = str(display)[:200]

            # Separate Entity nodes (with class) from Fact/Statement/Chunk
            for node in refined.subgraph.nodes[:40]:
                label = ", ".join(node.labels) if node.labels else "Node"
                display = node_map.get(node.node_id, node.node_id)
                cls = node.properties.get("class", "")
                if cls:
                    parts.append(f"  [{cls}] {display}")
                else:
                    parts.append(f"  ({label}) {display}")

            parts.append("")
            parts.append("  관계:")
            for edge in refined.subgraph.edges[:40]:
                src = node_map.get(edge.source_id, edge.source_id)[:50]
                tgt = node_map.get(edge.target_id, edge.target_id)[:50]
                parts.append(f"  {src} -[{edge.edge_type}]-> {tgt}")

        # Text chunks
        if refined.text_chunks:
            parts.append("\n### 관련 문서")
            for i, chunk in enumerate(refined.text_chunks[:10], 1):
                text = chunk[:600] if len(chunk) > 600 else chunk
                parts.append(f"  [{i}] {text}")

        return "\n".join(parts)
