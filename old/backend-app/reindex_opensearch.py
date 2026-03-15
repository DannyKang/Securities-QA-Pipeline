"""One-off script: Delete stale OpenSearch index + re-run Pipeline Phases 2.5→3→4."""

import asyncio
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
from app.pipeline.pipeline_orchestrator import PipelineOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger("reindex")


async def main():
    s3_keys = [
        "documents/1.pdf",
        "documents/2.pdf",
        "documents/3.pdf",
        "documents/4.pdf",
        "documents/5.pdf",
        "documents/6.pdf",
    ]

    # Initialize clients
    bedrock_config = Config(read_timeout=300, retries={"max_attempts": 0})
    bedrock_boto = boto3.client("bedrock-runtime", region_name=settings.bedrock_region, config=bedrock_config)
    bedrock = BedrockClient(bedrock_boto, settings.bedrock_region)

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

    # Step 1: Delete the OpenSearch index to clear stale data
    index_name = settings.opensearch_index
    logger.info("Deleting OpenSearch index '%s' to clear stale data...", index_name)
    try:
        opensearch._client.indices.delete(index=index_name)
        logger.info("Index '%s' deleted successfully.", index_name)
    except Exception as e:
        logger.warning("Could not delete index (may not exist): %s", e)

    # Step 2: Re-run pipeline with force_reprocess=False (uses checkpoints)
    orchestrator = PipelineOrchestrator(bedrock, neptune, opensearch, embedding, s3)

    start = time.time()
    logger.info("Running pipeline with checkpoints (Phases 2.5→3→4)...")
    results = await orchestrator.run_pipeline(s3_keys, force_reprocess=False)
    elapsed = time.time() - start

    logger.info("=" * 60)
    logger.info("Re-index Complete — %.1f seconds", elapsed)
    logger.info("=" * 60)

    for r in results:
        status_icon = "OK" if r.status.value == "completed" else "FAIL"
        logger.info(
            "[%s] %s — status=%s, nodes=%d, edges=%d, indexed=%d",
            status_icon, r.document_id, r.status.value,
            r.neptune_node_count, r.neptune_edge_count, r.opensearch_indexed_count,
        )
        if r.error:
            logger.error("  Error: %s", r.error)

    completed = sum(1 for r in results if r.status.value == "completed")
    logger.info("Summary: %d/%d documents completed", completed, len(results))

    neptune.close()


if __name__ == "__main__":
    asyncio.run(main())
