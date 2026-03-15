"""OpenSearch Serverless (AOSS) client – kNN vector + BM25 text search."""

from __future__ import annotations

import logging
from typing import Any

import boto3
from opensearchpy import OpenSearch, RequestsAWSV4SignerAuth, RequestsHttpConnection

from app.config import settings

logger = logging.getLogger(__name__)


class OpenSearchClient:
    def __init__(self) -> None:
        self._client: OpenSearch | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init(self) -> None:
        endpoint = settings.vector_store
        if not endpoint:
            logger.warning("vector_store not configured – OpenSearchClient disabled")
            return

        try:
            host = endpoint.replace("https://", "").rstrip("/")
            region = settings.aws_region
            # Try to extract region from hostname (xxx.<region>.aoss.amazonaws.com)
            parts = host.split(".")
            for i, p in enumerate(parts):
                if p == "aoss":
                    region = parts[i - 1]
                    break

            session = boto3.Session(region_name=region)
            credentials = session.get_credentials()
            auth = RequestsAWSV4SignerAuth(credentials, region, "aoss")

            self._client = OpenSearch(
                hosts=[{"host": host, "port": 443}],
                http_auth=auth,
                use_ssl=True,
                verify_certs=True,
                connection_class=RequestsHttpConnection,
            )
            logger.info("OpenSearchClient initialised (host=%s)", host[:40])
        except Exception:
            logger.exception("OpenSearchClient init failed – Vector/Keyword disabled")

    def close(self) -> None:
        if self._client:
            self._client.close()
        self._client = None
        logger.info("OpenSearchClient closed")

    # ------------------------------------------------------------------
    # kNN vector search
    # ------------------------------------------------------------------

    def search_knn(
        self,
        index: str,
        vector: list[float],
        k: int = 5,
        filter_body: dict | None = None,
    ) -> list[dict[str, Any]]:
        if self._client is None:
            logger.warning("OpenSearchClient disabled – returning empty kNN results")
            return []
        knn_clause: dict[str, Any] = {
            "vector": {"vector": vector, "k": k},
        }
        if filter_body:
            knn_clause["vector"]["filter"] = filter_body

        body: dict[str, Any] = {
            "size": k,
            "query": {"knn": knn_clause},
            "_source": True,
        }
        resp = self._client.search(index=index, body=body)
        return self._extract_hits(resp)

    # ------------------------------------------------------------------
    # BM25 text search
    # ------------------------------------------------------------------

    def search_text(
        self,
        index: str,
        query: str,
        size: int = 10,
        filter_body: dict | None = None,
    ) -> list[dict[str, Any]]:
        if self._client is None:
            logger.warning("OpenSearchClient disabled – returning empty text results")
            return []
        must = {"multi_match": {"query": query, "fields": ["content", "content.nori"]}}
        if filter_body:
            bool_query: dict[str, Any] = {"bool": {"must": must, "filter": filter_body}}
        else:
            bool_query = must

        body: dict[str, Any] = {"size": size, "query": bool_query, "_source": True}
        resp = self._client.search(index=index, body=body)
        return self._extract_hits(resp)

    # ------------------------------------------------------------------
    # Entity name search (phrase prefix)
    # ------------------------------------------------------------------

    def search_by_entity(
        self, index: str, entity_name: str, size: int = 10
    ) -> list[dict[str, Any]]:
        if self._client is None:
            logger.warning("OpenSearchClient disabled – returning empty entity results")
            return []
        body: dict[str, Any] = {
            "size": size,
            "query": {
                "multi_match": {
                    "query": entity_name,
                    "fields": ["content", "content.nori"],
                    "type": "phrase_prefix",
                }
            },
            "_source": True,
        }
        resp = self._client.search(index=index, body=body)
        return self._extract_hits(resp)

    # ------------------------------------------------------------------
    # RRF (Reciprocal Rank Fusion)
    # ------------------------------------------------------------------

    @staticmethod
    def reciprocal_rank_fusion(
        result_lists: list[list[dict[str, Any]]],
        k_rrf: int = 60,
    ) -> list[dict[str, Any]]:
        scores: dict[str, float] = {}
        items: dict[str, dict[str, Any]] = {}

        for result_list in result_lists:
            for rank, item in enumerate(result_list, start=1):
                doc_id = item.get("_id", str(rank))
                scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k_rrf + rank)
                if doc_id not in items:
                    items[doc_id] = item

        ranked_ids = sorted(scores, key=lambda d: scores[d], reverse=True)
        result = []
        for doc_id in ranked_ids:
            entry = items[doc_id]
            entry["_rrf_score"] = scores[doc_id]
            result.append(entry)
        return result

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    def ping(self) -> bool:
        try:
            assert self._client is not None
            info = self._client.info()
            return "version" in info
        except Exception:
            logger.exception("OpenSearch ping failed")
            return False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_hits(resp: dict) -> list[dict[str, Any]]:
        hits = resp.get("hits", {}).get("hits", [])
        results = []
        for h in hits:
            item = h.get("_source", {})
            item["_id"] = h["_id"]
            item["_score"] = h.get("_score", 0.0)
            item["_index"] = h.get("_index", "")
            results.append(item)
        return results
