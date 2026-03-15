"""OpenSearch Indexer — Nori index creation + Titan V2 embedding + Bulk Index."""

import logging

from app.clients.embedding_client import EmbeddingClient
from app.clients.opensearch_client import OpenSearchClient
from app.config import settings
from app.models.document import NodeRecord

logger = logging.getLogger("pipeline.opensearch_indexer")

BULK_BATCH_SIZE = 100


class OpenSearchIndexer:

    def __init__(self, opensearch: OpenSearchClient, embedding: EmbeddingClient):
        self._opensearch = opensearch
        self._embedding = embedding

    async def index_nodes(
        self, nodes: list[NodeRecord], index_name: str | None = None
    ) -> int:
        """Index nodes into OpenSearch with Titan V2 embeddings."""
        index_name = index_name or settings.opensearch_index
        logger.info("Indexing %d nodes into OpenSearch index '%s'", len(nodes), index_name)

        # Ensure index exists with correct mapping
        await self._opensearch.ensure_index(index_name)

        indexed = 0
        for batch_start in range(0, len(nodes), BULK_BATCH_SIZE):
            batch = nodes[batch_start:batch_start + BULK_BATCH_SIZE]
            documents = []

            for node in batch:
                # Build text_content from node properties
                text_content = self._build_text_content(node)

                # Generate embedding
                try:
                    embedding = await self._embedding.embed(text_content)
                except Exception as e:
                    logger.error("Embedding failed for %s: %s", node.node_id, e)
                    continue

                doc = {
                    "entity_id": node.node_id,
                    "node_type": node.node_type.value,
                    "node_label": self._get_node_label(node),
                    "text_content": text_content,
                    "source_text": str(node.properties.get("source_text", "")),
                    "source_page": str(node.properties.get("source_page", "")),
                    "confidence": float(node.properties.get("confidence", 0.0)),
                    "document_id": str(node.properties.get("document_id", "")),
                    "master_node_id": str(node.properties.get("master_node_id", "")),
                    "embedding": embedding,
                }
                documents.append(doc)

            if documents:
                try:
                    result = await self._opensearch.bulk_index(index_name, documents)
                    batch_indexed = len(documents)
                    if result.get("errors"):
                        error_count = sum(
                            1 for item in result["items"]
                            if item.get("index", {}).get("error")
                        )
                        batch_indexed -= error_count
                    indexed += batch_indexed
                except Exception as e:
                    logger.error("Bulk index failed for batch at offset %d: %s", batch_start, e)

            logger.debug(
                "Indexed batch %d-%d (%d docs)",
                batch_start, batch_start + len(batch), len(documents),
            )

        logger.info("Indexed %d/%d nodes into OpenSearch", indexed, len(nodes))
        return indexed

    def _build_text_content(self, node: NodeRecord) -> str:
        """Build a natural language text from node properties for embedding."""
        parts = [f"{node.node_type.value}: {self._get_node_label(node)}"]
        skip_keys = {
            "source_text", "source_page", "source_section_id",
            "confidence", "document_id", "source_document_type",
        }
        for key, value in node.properties.items():
            if key in skip_keys or not value:
                continue
            parts.append(f"{key}: {value}")
        return " | ".join(parts)

    def _get_node_label(self, node: NodeRecord) -> str:
        """Extract a human-readable label from node properties."""
        # Try common name fields
        for field in ["name", "class_name", "manager_name", "company_name",
                      "subsidiary_name", "industry_name", "sector_name",
                      "indicator_name", "event_name", "report_title",
                      "metric_name", "fee_type", "index_name",
                      "strategy_summary", "grade", "direction"]:
            val = node.properties.get(field)
            if val:
                return str(val)
        return node.node_id
