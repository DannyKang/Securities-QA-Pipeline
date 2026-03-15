"""Direct pipeline execution script — runs without FastAPI server."""

import asyncio
import json
import logging
import sys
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
logger = logging.getLogger("run_pipeline")


async def main():
    s3_keys = [
        "documents/1.pdf",
        "documents/2.pdf",
        "documents/3.pdf",
        "documents/4.pdf",
        "documents/5.pdf",
        "documents/6.pdf",
    ]

    logger.info("=" * 60)
    logger.info("Securities GraphRAG Pipeline — Processing %d documents", len(s3_keys))
    logger.info("=" * 60)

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

    # Run pipeline
    orchestrator = PipelineOrchestrator(bedrock, neptune, opensearch, embedding, s3)

    start = time.time()
    results = await orchestrator.run_pipeline(s3_keys, force_reprocess=True)
    elapsed = time.time() - start

    # Print results
    logger.info("=" * 60)
    logger.info("Pipeline Complete — %.1f seconds", elapsed)
    logger.info("=" * 60)

    for r in results:
        status_icon = "OK" if r.status.value == "completed" else "FAIL"
        logger.info(
            "[%s] %s — status=%s, nodes=%d, edges=%d, indexed=%d",
            status_icon, r.document_id, r.status.value,
            r.neptune_node_count, r.neptune_edge_count, r.opensearch_indexed_count,
        )
        if r.classification:
            logger.info(
                "  Classification: type=%s, confidence=%.2f",
                r.classification.document_type.value, r.classification.confidence,
            )
        if r.quality:
            logger.info(
                "  Quality: %s (pages=%.0f%%, tables=%.0f%%, numeric=%.0f%%)",
                r.quality.quality.value, r.quality.page_coverage_pct,
                r.quality.table_completeness_pct, r.quality.numerical_accuracy_pct,
            )
        if r.error:
            logger.error("  Error: %s", r.error)

    # Print summary
    completed = sum(1 for r in results if r.status.value == "completed")
    logger.info("")
    logger.info("Summary: %d/%d documents completed", completed, len(results))

    # Print as JSON for structured output
    print("\n--- PIPELINE RESULTS JSON ---")
    print(json.dumps([r.model_dump() for r in results], indent=2, ensure_ascii=False, default=str))

    neptune.close()


if __name__ == "__main__":
    asyncio.run(main())
