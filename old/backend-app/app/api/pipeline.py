"""Pipeline API routes — POST /v1/pipeline/run, GET /v1/pipeline/status, GET /v1/pipeline/documents."""

import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.s3_client import S3Client
from app.dependencies import get_bedrock, get_embedding, get_neptune, get_opensearch, get_s3
from app.models.document import PipelineResult
from app.pipeline.pipeline_orchestrator import PipelineOrchestrator

logger = logging.getLogger("api.pipeline")

router = APIRouter(prefix="/v1/pipeline", tags=["pipeline"])

# In-memory pipeline run store (MVP — not persistent across restarts)
# TODO(production): Replace with DynamoDB or Redis for persistence
_pipeline_runs: dict[str, dict] = {}


class PipelineRunRequest(BaseModel):
    s3_keys: list[str]
    force_reprocess: bool = False


class PipelineRunResponse(BaseModel):
    pipeline_run_id: str
    documents: list[dict]
    message: str


class PipelineStatusResponse(BaseModel):
    pipeline_run_id: str
    overall_status: str
    documents: list[dict]


async def _execute_pipeline(
    run_id: str,
    s3_keys: list[str],
    force_reprocess: bool,
    bedrock: BedrockClient,
    neptune: NeptuneClient,
    opensearch: OpenSearchClient,
    embedding: EmbeddingClient,
    s3: S3Client,
):
    """Background task that runs the pipeline."""
    try:
        orchestrator = PipelineOrchestrator(bedrock, neptune, opensearch, embedding, s3)
        results = await orchestrator.run_pipeline(s3_keys, force_reprocess)

        _pipeline_runs[run_id]["results"] = [r.model_dump() for r in results]
        _pipeline_runs[run_id]["overall_status"] = (
            "completed"
            if all(r.status.value == "completed" for r in results)
            else "partial" if any(r.status.value == "completed" for r in results)
            else "failed"
        )
    except Exception as e:
        logger.error("Pipeline run %s failed: %s", run_id, e, exc_info=True)
        _pipeline_runs[run_id]["overall_status"] = "failed"
        _pipeline_runs[run_id]["error"] = str(e)


@router.post("/run", status_code=202, response_model=PipelineRunResponse)
async def run_pipeline(
    request: PipelineRunRequest,
    background_tasks: BackgroundTasks,
    bedrock: BedrockClient = Depends(get_bedrock),
    neptune: NeptuneClient = Depends(get_neptune),
    opensearch: OpenSearchClient = Depends(get_opensearch),
    embedding: EmbeddingClient = Depends(get_embedding),
    s3: S3Client = Depends(get_s3),
):
    """Start pipeline processing for given S3 keys (async, 202 Accepted).

    # TODO(production): Replace BackgroundTasks with SQS Worker Pod
    # - SQS FIFO queue for document processing requests
    # - Separate Worker Deployment consuming from SQS
    # - SQS visibility timeout + Dead Letter Queue for fault tolerance
    """
    run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    documents = []
    for key in request.s3_keys:
        doc_id = key.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        documents.append({
            "document_id": doc_id,
            "s3_key": key,
            "status": "classifying",
        })

    _pipeline_runs[run_id] = {
        "pipeline_run_id": run_id,
        "overall_status": "running",
        "documents": documents,
        "results": [],
        "started_at": datetime.now().isoformat(),
    }

    background_tasks.add_task(
        _execute_pipeline,
        run_id, request.s3_keys, request.force_reprocess,
        bedrock, neptune, opensearch, embedding, s3,
    )

    return PipelineRunResponse(
        pipeline_run_id=run_id,
        documents=documents,
        message=f"Pipeline started for {len(request.s3_keys)} documents",
    )


@router.get("/status/{pipeline_run_id}", response_model=PipelineStatusResponse)
async def get_pipeline_status(pipeline_run_id: str):
    """Get pipeline run status."""
    run = _pipeline_runs.get(pipeline_run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Pipeline run not found: {pipeline_run_id}")

    return PipelineStatusResponse(
        pipeline_run_id=pipeline_run_id,
        overall_status=run["overall_status"],
        documents=run.get("results", run["documents"]),
    )


@router.get("/documents")
async def list_documents(
    neptune: NeptuneClient = Depends(get_neptune),
):
    """List all loaded documents with node/edge stats."""
    try:
        # Query Neptune for document statistics
        result = await neptune.execute(
            "g.V().groupCount().by('source_document_type')"
        )
        doc_stats = result[0] if result else {}

        total_nodes = await neptune.execute("g.V().count()")
        total_edges = await neptune.execute("g.E().count()")

        return {
            "total_nodes": total_nodes[0] if total_nodes else 0,
            "total_edges": total_edges[0] if total_edges else 0,
            "documents_by_type": doc_stats,
            "pipeline_runs": len(_pipeline_runs),
        }
    except Exception as e:
        logger.error("Failed to list documents: %s", e)
        return {
            "total_nodes": 0,
            "total_edges": 0,
            "documents_by_type": {},
            "pipeline_runs": len(_pipeline_runs),
            "error": str(e),
        }
