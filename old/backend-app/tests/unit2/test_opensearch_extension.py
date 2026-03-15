"""TDD tests for OpenSearch client extensions — entity search, synonym search, master_node_id."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_os_hit(entity_id, node_type, node_label, score=1.0, doc_id="doc1",
                 master_node_id=""):
    """Helper to build a mock OpenSearch hit."""
    return {
        "_id": "mock_id",
        "_score": score,
        "_source": {
            "entity_id": entity_id,
            "node_type": node_type,
            "node_label": node_label,
            "text_content": f"{node_type}: {node_label}",
            "document_id": doc_id,
            "confidence": 0.9,
            "master_node_id": master_node_id,
        },
    }


class TestSearchByEntityName:
    """Behavior 4-1: keyword + match_phrase_prefix entity resolution."""

    @pytest.mark.asyncio
    async def test_search_by_entity_name_returns_results(self):
        from app.clients.opensearch_client import OpenSearchClient

        mock_response = {
            "hits": {"hits": [
                _make_os_hit("FUND_Product#3_001", "FUND_Product", "미래에셋인디아인프라",
                             master_node_id="FUND_Product#3_001"),
            ]}
        }

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = MagicMock(return_value=mock_response)

            results = await client.search_by_entity_name(
                "test-index", "미래에셋인디아인프라",
                node_types=["FUND_Product"], k=3,
            )
        assert len(results) == 1
        assert results[0]["node_id"] == "FUND_Product#3_001"
        assert results[0]["master_node_id"] == "FUND_Product#3_001"

    @pytest.mark.asyncio
    async def test_search_by_entity_name_query_structure(self):
        """Verify the query has should with term + match_phrase_prefix."""
        from app.clients.opensearch_client import OpenSearchClient

        captured_body = {}

        def mock_search(index, body):
            captured_body.update(body)
            return {"hits": {"hits": []}}

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = mock_search

            await client.search_by_entity_name("test-index", "대한항공")

        query = captured_body["query"]["bool"]
        should_types = [list(s.keys())[0] for s in query["should"]]
        assert "term" in should_types
        assert "match_phrase_prefix" in should_types


class TestSearchTextWithSynonyms:
    """Behavior 4-2: should clause 쿼리 재작성."""

    @pytest.mark.asyncio
    async def test_synonyms_become_separate_should_clauses(self):
        from app.clients.opensearch_client import OpenSearchClient

        captured_body = {}

        def mock_search(index, body):
            captured_body.update(body)
            return {"hits": {"hits": []}}

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = mock_search

            await client.search_text_with_synonyms(
                "test-index", "수수료", ["보수", "비용"], k=50,
            )

        should = captured_body["query"]["bool"]["should"]
        # 1 multi_match + 2 synonym match clauses = 3 total
        assert len(should) == 3

    @pytest.mark.asyncio
    async def test_synonym_boost_is_0_5(self):
        from app.clients.opensearch_client import OpenSearchClient

        captured_body = {}

        def mock_search(index, body):
            captured_body.update(body)
            return {"hits": {"hits": []}}

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = mock_search

            await client.search_text_with_synonyms(
                "test-index", "수수료", ["보수"], k=50,
            )

        should = captured_body["query"]["bool"]["should"]
        # Second should clause is the synonym match
        syn_clause = should[1]
        assert syn_clause["match"]["text_content"]["boost"] == 0.5


class TestMasterNodeIdField:
    """Behavior 4-3: master_node_id in index mapping + _source."""

    def test_mapping_has_master_node_id(self):
        from app.clients.opensearch_client import SECURITIES_INDEX_MAPPING
        props = SECURITIES_INDEX_MAPPING["mappings"]["properties"]
        assert "master_node_id" in props
        assert props["master_node_id"]["type"] == "keyword"

    @pytest.mark.asyncio
    async def test_search_knn_includes_master_node_id_in_source(self):
        from app.clients.opensearch_client import OpenSearchClient

        captured_body = {}

        def mock_search(index, body):
            captured_body.update(body)
            return {"hits": {"hits": []}}

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = mock_search

            await client.search_knn("test-index", [0.1] * 1024, k=5)

        assert "master_node_id" in captured_body["_source"]

    @pytest.mark.asyncio
    async def test_search_text_includes_master_node_id_in_source(self):
        from app.clients.opensearch_client import OpenSearchClient

        captured_body = {}

        def mock_search(index, body):
            captured_body.update(body)
            return {"hits": {"hits": []}}

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = mock_search

            await client.search_text("test-index", "test query")

        assert "master_node_id" in captured_body["_source"]

    @pytest.mark.asyncio
    async def test_search_knn_hit_includes_master_node_id(self):
        from app.clients.opensearch_client import OpenSearchClient

        mock_response = {
            "hits": {"hits": [
                _make_os_hit("n1", "FUND_Fee", "총보수", master_node_id="FUND_Product#3"),
            ]}
        }

        with patch.object(OpenSearchClient, "__init__", lambda self, *a, **kw: None):
            client = OpenSearchClient.__new__(OpenSearchClient)
            client._client = MagicMock()
            client._client.search = MagicMock(return_value=mock_response)

            results = await client.search_knn("test-index", [0.1] * 1024, k=5)

        assert results[0]["master_node_id"] == "FUND_Product#3"
