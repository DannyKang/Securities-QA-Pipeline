"""Load-only script — reads extraction checkpoints from S3 and loads into Neptune + OpenSearch.

Use this after Phase 0~2.5 is complete (checkpoints in S3) to retry just the load/index step.
"""

import asyncio
import json
import logging
import time

import boto3
from botocore.config import Config

from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import EdgeRecord, ExtractionResult, NodeRecord
from app.pipeline.entity_resolver import EntityResolver
from app.pipeline.neptune_loader import NeptuneLoader
from app.pipeline.opensearch_indexer import OpenSearchIndexer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger("run_load")


async def main():
    document_ids = ["1", "2", "3", "4", "5", "6"]
    parsed_bucket = settings.parsed_bucket

    logger.info("=" * 60)
    logger.info("Load-Only Pipeline — Loading %d documents from S3 checkpoints", len(document_ids))
    logger.info("Neptune: %s:%d", settings.neptune_endpoint, settings.neptune_port)
    logger.info("OpenSearch: %s", settings.opensearch_endpoint)
    logger.info("=" * 60)

    # Initialize clients
    bedrock_config = Config(read_timeout=300, retries={"max_attempts": 0})
    bedrock_boto = boto3.client("bedrock-runtime", region_name=settings.bedrock_region, config=bedrock_config)

    neptune = NeptuneClient(
        settings.neptune_endpoint, settings.neptune_port, settings.bedrock_region
    )
    neptune.connect()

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

    # Phase 2.5: Entity Resolution (re-run to get all_nodes/all_edges)
    resolver = EntityResolver()
    all_nodes, all_edges, resolution = resolver.resolve(extractions)
    logger.info("Resolution: %d total nodes, %d total edges, %d merged, %d bridges",
                len(all_nodes), len(all_edges),
                resolution.merged_node_count, resolution.bridge_edges_created)

    # Neptune Load — drop existing edges first for clean reload
    start = time.time()
    logger.info("Dropping existing edges in Neptune...")
    await neptune.execute("g.E().drop()")

    loader = NeptuneLoader(neptune)
    node_count = await loader.load_nodes(all_nodes)
    edge_count = await loader.load_edges(all_edges)
    neptune_elapsed = time.time() - start
    logger.info("Neptune: loaded %d nodes, %d edges in %.1fs", node_count, edge_count, neptune_elapsed)

    # Verify Neptune
    v_count = await neptune.execute("g.V().count()")
    e_count = await neptune.execute("g.E().count()")
    logger.info("Neptune verification: %s vertices, %s edges", v_count[0], e_count[0])

    # OpenSearch Index
    indexed_count = 0
    try:
        start = time.time()
        indexer = OpenSearchIndexer(opensearch, embedding)
        indexed_count = await indexer.index_nodes(all_nodes)
        os_elapsed = time.time() - start
        logger.info("OpenSearch: indexed %d nodes in %.1fs", indexed_count, os_elapsed)
    except Exception as e:
        logger.error("OpenSearch indexing failed (may need FGAC config): %s", e)

    # Summary
    logger.info("=" * 60)
    logger.info("Load Complete")
    logger.info("  Neptune: %d nodes, %d edges", node_count, edge_count)
    logger.info("  OpenSearch: %d indexed", indexed_count)
    logger.info("=" * 60)

    neptune.close()


if __name__ == "__main__":
    asyncio.run(main())
