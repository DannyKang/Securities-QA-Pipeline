"""6-Phase Pipeline Orchestrator with S3 checkpointing and replay support."""

import logging
import time
from pathlib import PurePosixPath

from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import (
    ClassificationResult,
    DocumentType,
    EdgeRecord,
    ExtractionResult,
    NodeRecord,
    PipelineResult,
    PipelineStatus,
    QualityLevel,
    QualityReport,
    ResolutionResult,
)
from app.pipeline.document_classifier import DocumentClassifier
from app.pipeline.entity_extractor import EntityExtractor
from app.pipeline.entity_resolver import EntityResolver
from app.pipeline.markdown_converter import MarkdownConverter
from app.pipeline.neptune_loader import NeptuneLoader
from app.pipeline.opensearch_indexer import OpenSearchIndexer
from app.pipeline.quality_validator import QualityValidator

logger = logging.getLogger("pipeline.orchestrator")


class PipelineOrchestrator:

    def __init__(
        self,
        bedrock: BedrockClient,
        neptune: NeptuneClient,
        opensearch: OpenSearchClient,
        embedding: EmbeddingClient,
        s3: S3Client,
    ):
        self._classifier = DocumentClassifier(bedrock, s3)
        self._converter = MarkdownConverter(bedrock, s3)
        self._validator = QualityValidator(bedrock, s3)
        self._extractor = EntityExtractor(bedrock)
        self._resolver = EntityResolver()
        self._loader = NeptuneLoader(neptune)
        self._indexer = OpenSearchIndexer(opensearch, embedding)
        self._s3 = s3

    async def run_pipeline(
        self,
        s3_keys: list[str],
        force_reprocess: bool = False,
    ) -> list[PipelineResult]:
        """Run the full 6-phase pipeline for a list of PDF documents."""
        start_time = time.time()
        results: list[PipelineResult] = []
        all_extractions: list[ExtractionResult] = []

        docs_bucket = settings.documents_bucket
        parsed_bucket = settings.parsed_bucket

        # Phase 0~2: Per-document processing
        for s3_key in s3_keys:
            document_id = PurePosixPath(s3_key).stem
            result = PipelineResult(document_id=document_id, status=PipelineStatus.PENDING)

            try:
                # Check for existing checkpoints (replay logic)
                if not force_reprocess:
                    checkpoint = await self._check_checkpoints(parsed_bucket, document_id)
                    if checkpoint == "resolution":
                        logger.info("Replay: %s — skipping to Load (resolution.json found)", document_id)
                        resolution_data = await self._s3.read_json(
                            parsed_bucket, f"{document_id}/resolution.json"
                        )
                        extraction = ExtractionResult(**resolution_data["extraction"])
                        all_extractions.append(extraction)
                        result.status = PipelineStatus.RESOLVING
                        result.extraction = extraction
                        results.append(result)
                        continue
                    elif checkpoint == "extraction":
                        logger.info("Replay: %s — resuming from Phase 2.5 (extraction.json found)", document_id)
                        extraction_data = await self._s3.read_json(
                            parsed_bucket, f"{document_id}/extraction.json"
                        )
                        extraction = ExtractionResult(**extraction_data)
                        all_extractions.append(extraction)
                        result.status = PipelineStatus.EXTRACTING
                        result.extraction = extraction
                        results.append(result)
                        continue

                # Phase 0: Classification
                result.status = PipelineStatus.CLASSIFYING
                classification = await self._classifier.classify(docs_bucket, s3_key)
                result.classification = classification

                if classification.confidence < settings.classification_confidence_threshold:
                    result.status = PipelineStatus.FAILED
                    result.error = f"Classification confidence too low: {classification.confidence:.2f}"
                    results.append(result)
                    continue

                # Save checkpoint
                await self._s3.write_json(
                    parsed_bucket,
                    f"{document_id}/classification.json",
                    classification.model_dump(),
                )

                # Phase 1: Markdown Conversion
                result.status = PipelineStatus.CONVERTING
                markdown = await self._converter.convert(
                    docs_bucket, s3_key, classification.document_type
                )

                # Save markdown checkpoint
                await self._s3.write_text(
                    parsed_bucket, f"{document_id}/markdown.md", markdown
                )

                # Phase 1.5: Quality Validation
                result.status = PipelineStatus.VALIDATING
                quality = await self._validator.validate(docs_bucket, s3_key, markdown)
                result.quality = quality

                # Save quality checkpoint
                await self._s3.write_json(
                    parsed_bucket,
                    f"{document_id}/quality_report.json",
                    quality.model_dump(),
                )

                # Handle quality results
                if quality.quality == QualityLevel.LOW:
                    # Retry Phase 1 once
                    logger.warning("Quality LOW for %s, retrying Phase 1", document_id)
                    markdown = await self._converter.convert(
                        docs_bucket, s3_key, classification.document_type
                    )
                    quality = await self._validator.validate(docs_bucket, s3_key, markdown)
                    result.quality = quality
                    if quality.quality == QualityLevel.LOW:
                        result.status = PipelineStatus.FAILED
                        result.error = "Quality still LOW after retry"
                        results.append(result)
                        continue
                    # Save updated checkpoints
                    await self._s3.write_text(
                        parsed_bucket, f"{document_id}/markdown.md", markdown
                    )
                elif quality.quality == QualityLevel.MEDIUM:
                    # Retry specific sections (up to 2 times)
                    for retry_num in range(settings.quality_retry_max):
                        logger.info(
                            "Quality MEDIUM for %s, retry %d/%d",
                            document_id, retry_num + 1, settings.quality_retry_max,
                        )
                        markdown = await self._converter.convert(
                            docs_bucket, s3_key, classification.document_type
                        )
                        quality = await self._validator.validate(docs_bucket, s3_key, markdown)
                        result.quality = quality
                        if quality.quality == QualityLevel.HIGH:
                            await self._s3.write_text(
                                parsed_bucket, f"{document_id}/markdown.md", markdown
                            )
                            break

                # Phase 2: Entity Extraction
                result.status = PipelineStatus.EXTRACTING
                extraction = await self._extractor.extract(
                    markdown, document_id, classification.document_type
                )
                result.extraction = extraction

                # Save extraction checkpoint
                await self._s3.write_json(
                    parsed_bucket,
                    f"{document_id}/extraction.json",
                    extraction.model_dump(),
                )

                all_extractions.append(extraction)

            except Exception as e:
                logger.error("Pipeline failed for %s: %s", document_id, e, exc_info=True)
                result.status = PipelineStatus.FAILED
                result.error = str(e)

            results.append(result)

        # Phase 2.5: Entity Resolution (across all documents)
        if all_extractions:
            try:
                all_nodes, all_edges, resolution = self._resolver.resolve(all_extractions)

                # Save resolution checkpoint
                for extraction in all_extractions:
                    await self._s3.write_json(
                        parsed_bucket,
                        f"{extraction.document_id}/resolution.json",
                        {
                            "extraction": extraction.model_dump(),
                            "resolution": resolution.model_dump(),
                        },
                    )

                # Update results with resolution info
                for r in results:
                    if r.status != PipelineStatus.FAILED:
                        r.resolution = resolution

                # Neptune Load
                for r in results:
                    if r.status != PipelineStatus.FAILED:
                        r.status = PipelineStatus.LOADING_NEPTUNE
                node_count = await self._loader.load_nodes(all_nodes)
                edge_count = await self._loader.load_edges(all_edges)

                # OpenSearch Index
                for r in results:
                    if r.status != PipelineStatus.FAILED:
                        r.status = PipelineStatus.INDEXING_OPENSEARCH
                indexed_count = await self._indexer.index_nodes(all_nodes)

                # Finalize results
                elapsed_ms = int((time.time() - start_time) * 1000)
                for r in results:
                    if r.status != PipelineStatus.FAILED:
                        r.status = PipelineStatus.COMPLETED
                        r.neptune_node_count = node_count
                        r.neptune_edge_count = edge_count
                        r.opensearch_indexed_count = indexed_count
                        r.total_duration_ms = elapsed_ms

            except Exception as e:
                logger.error("Post-extraction pipeline failed: %s", e, exc_info=True)
                for r in results:
                    if r.status != PipelineStatus.FAILED:
                        r.status = PipelineStatus.FAILED
                        r.error = str(e)

        return results

    async def _check_checkpoints(self, bucket: str, document_id: str) -> str | None:
        """Check which checkpoint exists for a document."""
        resolution = await self._s3.read_json(bucket, f"{document_id}/resolution.json")
        if resolution:
            return "resolution"
        extraction = await self._s3.read_json(bucket, f"{document_id}/extraction.json")
        if extraction:
            return "extraction"
        return None
