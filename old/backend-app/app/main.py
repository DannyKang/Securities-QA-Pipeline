import logging
from contextlib import asynccontextmanager

import boto3
from botocore.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.s3_client import S3Client
from app.config import settings

logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup — Clients
    app.state.neptune = NeptuneClient(
        settings.neptune_endpoint, settings.neptune_port, settings.bedrock_region
    )
    app.state.neptune.connect()

    bedrock_config = Config(read_timeout=300, retries={"max_attempts": 0})
    bedrock_boto = boto3.client("bedrock-runtime", region_name=settings.bedrock_region, config=bedrock_config)
    app.state.bedrock = BedrockClient(bedrock_boto, settings.bedrock_region)

    app.state.opensearch = OpenSearchClient(
        settings.opensearch_endpoint, settings.opensearch_region
    )
    app.state.embedding = EmbeddingClient(
        bedrock_boto, cache_size=settings.embedding_cache_size
    )

    s3_boto = boto3.client("s3", region_name=settings.bedrock_region)
    app.state.s3 = S3Client(s3_boto)

    # Startup — Orchestrator
    from app.agents.corp_agent import CorpAgent
    from app.agents.fund_agent import FundAgent
    from app.agents.macro_agent import MacroAgent
    from app.core.answer_generator import AnswerGenerator
    from app.core.entry_resolver import EntryResolver
    from app.core.glossary_expander import GlossaryExpander
    from app.core.hybrid_searcher import HybridSearcher
    from app.core.intent_classifier import IntentClassifier
    from app.core.orchestrator import Orchestrator
    from app.core.rbac_filter import RbacFilter
    from app.core.security_filter import SecurityFilter
    from app.core.template_router import TemplateRouter
    from app.core.traversal_engine import TraversalEngine

    template_router = TemplateRouter()
    traversal_engine = TraversalEngine(neptune=app.state.neptune)

    app.state.orchestrator = Orchestrator(
        glossary=GlossaryExpander(),
        classifier=IntentClassifier(bedrock=app.state.bedrock),
        searcher=HybridSearcher(opensearch=app.state.opensearch),
        resolver=EntryResolver(),
        embedding=app.state.embedding,
        fund_agent=FundAgent(
            neptune=app.state.neptune,
            router=template_router,
            engine=traversal_engine,
        ),
        corp_agent=CorpAgent(
            neptune=app.state.neptune,
            router=template_router,
            engine=traversal_engine,
        ),
        macro_agent=MacroAgent(
            neptune=app.state.neptune,
            router=template_router,
            engine=traversal_engine,
        ),
        answer_generator=AnswerGenerator(bedrock=app.state.bedrock),
        security_filter=SecurityFilter(),
        rbac_filter=RbacFilter(),
    )

    yield

    # Shutdown
    app.state.neptune.close()


app = FastAPI(
    title="Securities Ontology GraphRAG Engine",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """ALB health check endpoint."""
    return {"status": "ok"}


# Router imports deferred to avoid circular imports at module load time
from app.api import chat, pipeline  # noqa: E402

app.include_router(chat.router)
app.include_router(pipeline.router)
