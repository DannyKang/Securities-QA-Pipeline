"""FastAPI application entry point with lifespan management."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.rdb_client import RdbClient
from app.config import settings

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---
    logger.info("Starting up – initialising clients …")

    rdb = RdbClient()
    rdb.init()
    app.state.rdb = rdb

    neptune = NeptuneClient()
    neptune.init()
    app.state.neptune = neptune

    opensearch = OpenSearchClient()
    opensearch.init()
    app.state.opensearch = opensearch

    bedrock = BedrockClient()
    bedrock.init()
    app.state.bedrock = bedrock

    embedding = EmbeddingClient()
    embedding.init()
    app.state.embedding = embedding

    logger.info("All clients initialised ✓")

    yield

    # --- shutdown ---
    logger.info("Shutting down – closing clients …")
    embedding.close()
    bedrock.close()
    opensearch.close()
    neptune.close()
    rdb.close()
    logger.info("All clients closed ✓")


app = FastAPI(title="Ontology Securities QA Pipeline", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Routes ---
from app.api.health import router as health_router  # noqa: E402
from app.api.chat import router as chat_router  # noqa: E402

app.include_router(health_router)
app.include_router(chat_router)
