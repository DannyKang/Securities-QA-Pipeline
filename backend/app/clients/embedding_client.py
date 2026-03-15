"""Titan Embed v2 client with LRU cache."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Any

import boto3

from app.config import settings

logger = logging.getLogger(__name__)


class EmbeddingClient:
    def __init__(self) -> None:
        self._client: Any = None
        self._embed_fn: Any = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init(self) -> None:
        try:
            session = boto3.Session(region_name=settings.aws_region)
            self._client = session.client("bedrock-runtime")
            self._embed_fn = lru_cache(maxsize=settings.embedding_cache_size)(self._embed_uncached)
            logger.info(
                "EmbeddingClient initialised (model=%s, dim=%d, cache=%d)",
                settings.embedding_model,
                settings.embedding_dimension,
                settings.embedding_cache_size,
            )
        except Exception:
            logger.exception("EmbeddingClient init failed – embedding disabled")

    def close(self) -> None:
        if self._embed_fn:
            self._embed_fn.cache_clear()
        self._client = None
        logger.info("EmbeddingClient closed")

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def embed(self, text: str) -> list[float]:
        if self._embed_fn is None:
            logger.warning("EmbeddingClient disabled – returning zero vector")
            return [0.0] * settings.embedding_dimension
        return self._embed_fn(text)

    # ------------------------------------------------------------------
    # Internal (cached via lru_cache – text must be hashable)
    # ------------------------------------------------------------------

    def _embed_uncached(self, text: str) -> list[float]:
        body = json.dumps({
            "inputText": text,
            "dimensions": settings.embedding_dimension,
        })
        resp = self._client.invoke_model(
            modelId=settings.embedding_model,
            body=body,
        )
        result = json.loads(resp["body"].read())
        return result["embedding"]
