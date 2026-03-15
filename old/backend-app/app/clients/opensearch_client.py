"""OpenSearch Serverless (AOSS) client with IAM auth, Nori, and k-NN support."""

import logging

import boto3
from fastapi.concurrency import run_in_threadpool
from opensearchpy import AWSV4SignerAuth, OpenSearch, RequestsHttpConnection

logger = logging.getLogger("graphrag.opensearch")

SECURITIES_INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "entity_id":    {"type": "keyword"},
            "node_type":    {"type": "keyword"},
            "node_label":   {"type": "text", "analyzer": "nori_analyzer",
                             "fields": {"raw": {"type": "keyword"}}},
            "text_content": {"type": "text", "analyzer": "nori_analyzer"},
            "source_text":  {"type": "text", "analyzer": "nori_analyzer"},
            "source_page":  {"type": "keyword"},
            "confidence":   {"type": "float"},
            "document_id":  {"type": "keyword"},
            "master_node_id": {"type": "keyword"},
            "embedding":    {
                "type": "knn_vector",
                "dimension": 1024,
                "method": {
                    "name": "hnsw",
                    "space_type": "l2",
                    "engine": "faiss",
                },
            },
        },
    },
    "settings": {
        "index": {
            "knn": True,
        },
        "analysis": {
            "analyzer": {
                "nori_analyzer": {
                    "type": "custom",
                    "tokenizer": "nori_tokenizer",
                    "filter": ["nori_part_of_speech"],
                },
            },
            "tokenizer": {
                "nori_tokenizer": {
                    "type": "nori_tokenizer",
                    "decompound_mode": "mixed",
                },
            },
        },
    },
}


class OpenSearchClient:

    def __init__(self, endpoint: str, region: str = "us-west-2"):
        host = endpoint.replace("https://", "").replace("http://", "").rstrip("/")
        session = boto3.Session()
        # OpenSearch Serverless uses "aoss" service
        self._auth = AWSV4SignerAuth(session.get_credentials(), region, "aoss")
        self._client = OpenSearch(
            hosts=[{"host": host, "port": 443}],
            http_auth=self._auth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
        )

    async def ensure_index(self, index_name: str) -> None:
        """Create index with Nori + k-NN mapping if it doesn't exist."""
        exists = await run_in_threadpool(self._client.indices.exists, index=index_name)
        if not exists:
            logger.info("Creating index %s with Nori + k-NN mapping", index_name)
            await run_in_threadpool(
                self._client.indices.create,
                index=index_name,
                body=SECURITIES_INDEX_MAPPING,
            )

    async def bulk_index(self, index_name: str, documents: list[dict]) -> dict:
        """Bulk index documents. AOSS does not support _id in bulk ops."""
        body = []
        for doc in documents:
            body.append({"index": {"_index": index_name}})
            body.append(doc)
        result = await run_in_threadpool(self._client.bulk, body=body)
        errors = result.get("errors", False)
        if errors:
            failed = [
                item for item in result["items"]
                if item.get("index", {}).get("error")
            ]
            logger.error("Bulk index errors: %d failed", len(failed))
        return result

    async def search_knn(
        self, index_name: str, query_vector: list[float], k: int = 5,
        document_ids: list[str] | None = None,
    ) -> list[dict]:
        fetch_k = k * 4 if document_ids else k
        body = {
            "size": fetch_k,
            "query": {"knn": {"embedding": {"vector": query_vector, "k": fetch_k}}},
            "_source": ["entity_id", "node_type", "node_label", "text_content",
                        "document_id", "confidence", "master_node_id"],
        }
        result = await run_in_threadpool(
            self._client.search, index=index_name, body=body
        )
        hits = [
            {
                "node_id": hit["_source"].get("entity_id", hit["_id"]),
                "node_type": hit["_source"]["node_type"],
                "node_label": hit["_source"]["node_label"],
                "score": hit["_score"],
                "text_content": hit["_source"].get("text_content", ""),
                "document_id": hit["_source"].get("document_id", ""),
                "master_node_id": hit["_source"].get("master_node_id", ""),
            }
            for hit in result["hits"]["hits"]
        ]
        if document_ids:
            doc_id_set = set(document_ids)
            hits = [h for h in hits if h.get("document_id") in doc_id_set][:k]
        else:
            hits = hits[:k]
        return hits

    async def search_text(
        self, index_name: str, query_text: str, k: int = 50,
        node_types: list[str] | None = None,
    ) -> list[dict]:
        must: list[dict] = [
            {"multi_match": {
                "query": query_text,
                "fields": ["text_content", "node_label^2"],
                "type": "best_fields",
            }},
        ]
        if node_types:
            must.append({"terms": {"node_type": node_types}})
        body = {
            "size": k,
            "query": {"bool": {"must": must}},
            "_source": ["entity_id", "node_type", "node_label", "text_content",
                        "document_id", "confidence", "master_node_id"],
        }
        result = await run_in_threadpool(
            self._client.search, index=index_name, body=body
        )
        return [
            {
                "node_id": hit["_source"].get("entity_id", hit["_id"]),
                "node_type": hit["_source"]["node_type"],
                "node_label": hit["_source"]["node_label"],
                "score": hit["_score"],
                "text_content": hit["_source"].get("text_content", ""),
                "document_id": hit["_source"].get("document_id", ""),
                "master_node_id": hit["_source"].get("master_node_id", ""),
            }
            for hit in result["hits"]["hits"]
        ]

    async def search_by_entity_name(
        self, index_name: str, entity_name: str,
        node_types: list[str] | None = None, k: int = 3,
    ) -> list[dict]:
        """Keyword (node_label.raw) + match_phrase_prefix for entity resolution."""
        should = [
            {"term": {"node_label.raw": entity_name}},
            {"match_phrase_prefix": {"node_label": entity_name}},
        ]
        filter_clause: list[dict] = []
        if node_types:
            filter_clause.append({"terms": {"node_type": node_types}})
        body = {
            "size": k,
            "query": {
                "bool": {
                    "should": should,
                    "minimum_should_match": 1,
                    "filter": filter_clause,
                }
            },
            "_source": ["entity_id", "node_type", "node_label", "text_content",
                        "document_id", "confidence", "master_node_id"],
        }
        result = await run_in_threadpool(
            self._client.search, index=index_name, body=body
        )
        return [
            {
                "node_id": hit["_source"].get("entity_id", hit["_id"]),
                "node_type": hit["_source"]["node_type"],
                "node_label": hit["_source"]["node_label"],
                "score": hit["_score"],
                "text_content": hit["_source"].get("text_content", ""),
                "document_id": hit["_source"].get("document_id", ""),
                "master_node_id": hit["_source"].get("master_node_id", ""),
            }
            for hit in result["hits"]["hits"]
        ]

    async def search_text_with_synonyms(
        self, index_name: str, query_text: str, synonyms: list[str],
        k: int = 50, node_types: list[str] | None = None,
    ) -> list[dict]:
        """BM25 search with synonyms as separate should clauses to avoid TF distortion."""
        should: list[dict] = [
            {"multi_match": {
                "query": query_text,
                "fields": ["text_content", "node_label^2"],
                "type": "best_fields",
            }},
        ]
        for syn in synonyms:
            should.append({
                "match": {"text_content": {"query": syn, "boost": 0.5}}
            })
        filter_clause: list[dict] = []
        if node_types:
            filter_clause.append({"terms": {"node_type": node_types}})
        body = {
            "size": k,
            "query": {
                "bool": {
                    "should": should,
                    "minimum_should_match": 1,
                    "filter": filter_clause,
                }
            },
            "_source": ["entity_id", "node_type", "node_label", "text_content",
                        "document_id", "confidence", "master_node_id"],
        }
        result = await run_in_threadpool(
            self._client.search, index=index_name, body=body
        )
        return [
            {
                "node_id": hit["_source"].get("entity_id", hit["_id"]),
                "node_type": hit["_source"]["node_type"],
                "node_label": hit["_source"]["node_label"],
                "score": hit["_score"],
                "text_content": hit["_source"].get("text_content", ""),
                "document_id": hit["_source"].get("document_id", ""),
                "master_node_id": hit["_source"].get("master_node_id", ""),
            }
            for hit in result["hits"]["hits"]
        ]

    @staticmethod
    def reciprocal_rank_fusion(
        *result_lists: list[dict], k_rrf: int = 60, top_k: int = 5,
    ) -> list[dict]:
        scores: dict[str, float] = {}
        doc_map: dict[str, dict] = {}
        for results in result_lists:
            for rank, doc in enumerate(results):
                nid = doc["node_id"]
                scores[nid] = scores.get(nid, 0.0) + 1.0 / (k_rrf + rank + 1)
                if nid not in doc_map:
                    doc_map[nid] = doc
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        merged = []
        for nid, rrf_score in ranked[:top_k]:
            entry = dict(doc_map[nid])
            entry["score"] = rrf_score
            merged.append(entry)
        return merged

    async def ping(self) -> bool:
        try:
            await run_in_threadpool(self._client.indices.get_alias, index="*")
            return True
        except Exception:
            # AOSS may not have any indices yet — try cluster info
            try:
                await run_in_threadpool(self._client.info)
                return True
            except Exception:
                return False
