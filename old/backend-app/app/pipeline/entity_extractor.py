"""Phase 2: Entity Extraction (LLM-as-a-Parser) via Bedrock Opus 4.6.

Uses streaming API (invoke_model_with_response_stream) to avoid read timeout on large documents.
"""

import json
import logging
import uuid

from fastapi.concurrency import run_in_threadpool

from app.clients.bedrock_client import BedrockClient
from app.config import settings
from app.models.document import (
    DocumentType,
    EdgeRecord,
    ExtractionResult,
    NodeRecord,
)
from app.models.tbox import EDGE_ALT_SOURCES, EDGE_DEFINITIONS, EdgeType, NodeType

MASTER_NODE_TYPES = frozenset({
    NodeType.FUND_PRODUCT, NodeType.CORP_COMPANY, NodeType.MACRO_INDICATOR,
})
from app.pipeline.prompts.extraction_prompt import (
    EXTRACTION_SYSTEM_PROMPT,
    EXTRACTION_USER_PROMPT,
)

logger = logging.getLogger("pipeline.extractor")


class EntityExtractor:

    def __init__(self, bedrock: BedrockClient):
        self._bedrock = bedrock

    async def extract(
        self, markdown: str, document_id: str, document_type: DocumentType
    ) -> ExtractionResult:
        """Extract nodes and edges from Markdown using Opus 4.6 LLM-as-a-Parser."""
        logger.info("Phase 2: Extracting entities from %s (type=%s)", document_id, document_type.value)

        # Replace {document_id} placeholder in system prompt
        system_prompt = EXTRACTION_SYSTEM_PROMPT.replace("{document_id}", document_id)

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 100000,
            "system": system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"## 문서 ID: {document_id}\n## 문서 유형: {document_type.value}\n\n{markdown}\n\n---\n\n{EXTRACTION_USER_PROMPT}",
                        },
                    ],
                }
            ],
        }

        # Use streaming API to avoid read timeout on large documents
        stream_response = await self._bedrock.invoke_stream_with_retry(
            settings.bedrock_opus_model_id, body
        )

        # Collect streamed chunks into full text
        text = await run_in_threadpool(self._collect_stream, stream_response)

        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]
        data = json.loads(text)

        # Validate and build NodeRecords
        nodes = []
        for n in data.get("nodes", []):
            try:
                node_type = NodeType(n["node_type"])
            except ValueError:
                logger.warning("Skipping unknown node_type: %s", n.get("node_type"))
                continue
            nodes.append(NodeRecord(
                node_id=n["node_id"],
                node_type=node_type,
                properties=n.get("properties", {}),
            ))

        # Validate and build EdgeRecords
        edges = []
        for e in data.get("edges", []):
            try:
                edge_type = EdgeType(e["edge_type"])
            except ValueError:
                logger.warning("Skipping unknown edge_type: %s", e.get("edge_type"))
                continue
            # Validate direction against EDGE_DEFINITIONS
            if edge_type in EDGE_DEFINITIONS:
                expected_src, expected_tgt = EDGE_DEFINITIONS[edge_type]
                src_id = e["source_node_id"]
                tgt_id = e["target_node_id"]
                src_type = src_id.split("#")[0] if "#" in src_id else ""
                tgt_type = tgt_id.split("#")[0] if "#" in tgt_id else ""
                # Check alternative source types for multi-source edges
                alt_sources = EDGE_ALT_SOURCES.get(edge_type)
                src_valid = (
                    src_type == expected_src.value
                    or (alt_sources is not None and any(s.value == src_type for s in alt_sources))
                )
                if not src_valid or tgt_type != expected_tgt.value:
                    logger.warning(
                        "Edge direction mismatch for %s: expected %s->%s, got %s->%s",
                        edge_type.value, expected_src.value, expected_tgt.value,
                        src_type, tgt_type,
                    )
                    continue

            edge_id = e.get("edge_id", str(uuid.uuid4()))
            edges.append(EdgeRecord(
                edge_id=edge_id,
                edge_type=edge_type,
                source_node_id=e["source_node_id"],
                target_node_id=e["target_node_id"],
                properties=e.get("properties", {}),
            ))

        self._assign_master_node_ids(nodes, edges)

        result = ExtractionResult(
            nodes=nodes,
            edges=edges,
            document_id=document_id,
            document_type=document_type,
            extraction_metadata={
                "node_count": len(nodes),
                "edge_count": len(edges),
                "skipped_nodes": len(data.get("nodes", [])) - len(nodes),
                "skipped_edges": len(data.get("edges", [])) - len(edges),
            },
        )

        logger.info(
            "Phase 2 result: %d nodes, %d edges (skipped: %d nodes, %d edges)",
            len(nodes), len(edges),
            result.extraction_metadata["skipped_nodes"],
            result.extraction_metadata["skipped_edges"],
        )
        return result

    @staticmethod
    def _assign_master_node_ids(
        nodes: list[NodeRecord], edges: list[EdgeRecord],
    ) -> None:
        """Assign master_node_id to each node's properties.

        Rules:
        1. Master nodes (FUND_Product, CORP_Company, MACRO_Indicator) → self-reference
        2. Child nodes → traverse parent edges to find nearest master
        3. Cross-domain nodes → find master from originating domain via edges
        4. Orphan nodes (no path to master) → empty string
        """
        id_to_type: dict[str, NodeType] = {n.node_id: n.node_type for n in nodes}

        # Build child → parents map (target → sources)
        child_to_parents: dict[str, list[str]] = {}
        for edge in edges:
            child_to_parents.setdefault(edge.target_node_id, []).append(
                edge.source_node_id,
            )

        def _find_master(node_id: str, visited: set[str] | None = None) -> str:
            if visited is None:
                visited = set()
            if node_id in visited:
                return ""
            visited.add(node_id)
            node_type = id_to_type.get(node_id)
            if node_type in MASTER_NODE_TYPES:
                return node_id
            for parent_id in child_to_parents.get(node_id, []):
                master = _find_master(parent_id, visited)
                if master:
                    return master
            return ""

        for node in nodes:
            if node.node_type in MASTER_NODE_TYPES:
                node.properties["master_node_id"] = node.node_id
            else:
                node.properties["master_node_id"] = _find_master(node.node_id)

    def _collect_stream(self, stream_response) -> str:
        """Collect streaming response chunks into a single string."""
        chunks = []
        event_stream = stream_response["body"]
        for event in event_stream:
            chunk = event.get("chunk")
            if chunk:
                payload = json.loads(chunk["bytes"])
                if payload.get("type") == "content_block_delta":
                    delta = payload.get("delta", {})
                    text = delta.get("text", "")
                    if text:
                        chunks.append(text)
        return "".join(chunks)
