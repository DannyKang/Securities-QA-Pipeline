"""Index-only script — reads extraction checkpoints from S3 and indexes into OpenSearch (AOSS).

Use this after extraction is complete (checkpoints in S3) to retry just the OpenSearch indexing step.
Neptune load is skipped since data is already loaded.
"""

import asyncio
import logging
import time

import boto3
from botocore.config import Config

from app.clients.embedding_client import EmbeddingClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import ExtractionResult
from app.pipeline.entity_resolver import EntityResolver
from app.pipeline.opensearch_indexer import OpenSearchIndexer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger("run_index_only")


async def main():
    document_ids = ["1", "2", "3", "4", "5", "6"]
    parsed_bucket = settings.parsed_bucket

    logger.info("=" * 60)
    logger.info("Index-Only Pipeline — OpenSearch AOSS")
    logger.info("OpenSearch: %s", settings.opensearch_endpoint)
    logger.info("Index: %s", settings.opensearch_index)
    logger.info("=" * 60)

    # Initialize clients
    bedrock_config = Config(read_timeout=300, retries={"max_attempts": 0})
    bedrock_boto = boto3.client("bedrock-runtime", region_name=settings.bedrock_region, config=bedrock_config)

    opensearch = OpenSearchClient(
        settings.opensearch_endpoint, settings.opensearch_region
    )

    embedding = EmbeddingClient(bedrock_boto, cache_size=settings.embedding_cache_size)

    s3_boto = boto3.client("s3", region_name=settings.bedrock_region)
    s3 = S3Client(s3_boto)

    # Load extraction data from S3 checkpoints
    extractions: list[ExtractionResult] = []
    for doc_id in document_ids:
        extraction_data = await s3.read_json(parsed_bucket, f"{doc_id}/extraction.json")
        if extraction_data:
            extraction = ExtractionResult(**extraction_data)
            extractions.append(extraction)
            logger.info("Loaded extraction for %s: %d nodes, %d edges",
                        doc_id, len(extraction.nodes), len(extraction.edges))
        else:
            logger.warning("No extraction checkpoint for %s", doc_id)

    # Phase 2.5: Entity Resolution (re-run to get all_nodes)
    resolver = EntityResolver()
    all_nodes, all_edges, resolution = resolver.resolve(extractions)
    logger.info("Resolution: %d total nodes, %d total edges, %d merged, %d bridges",
                len(all_nodes), len(all_edges),
                resolution.merged_node_count, resolution.bridge_edges_created)

    # OpenSearch Index
    start = time.time()
    indexer = OpenSearchIndexer(opensearch, embedding)
    indexed_count = await indexer.index_nodes(all_nodes)
    os_elapsed = time.time() - start

    # Summary
    logger.info("=" * 60)
    logger.info("OpenSearch Indexing Complete")
    logger.info("  Indexed: %d/%d nodes in %.1fs", indexed_count, len(all_nodes), os_elapsed)
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
