"""TDD tests for models/query.py — ExpandedQuery, SearchBranch, EntryNode, SearchResult."""


class TestExpandedQuery:
    def test_bm25_synonyms_default_empty(self):
        from app.models.query import ExpandedQuery
        eq = ExpandedQuery(original="test", expanded="test", synonyms_applied=[],
                           embedding_text="test")
        assert eq.bm25_synonyms == []

    def test_bm25_synonyms_populated(self):
        from app.models.query import ExpandedQuery
        eq = ExpandedQuery(original="수수료", expanded="수수료", synonyms_applied=[],
                           embedding_text="수수료 보수", bm25_synonyms=["보수", "비용"])
        assert eq.bm25_synonyms == ["보수", "비용"]


class TestSearchBranch:
    def test_three_branches(self):
        from app.models.query import SearchBranch
        assert len(SearchBranch) == 3
        assert set(b.value for b in SearchBranch) == {"A", "B", "C"}


class TestEntryNode:
    def test_entry_node_with_master_node_id(self):
        from app.models.query import EntryNode
        node = EntryNode(
            node_id="FUND_Fee#3_001", node_type="FUND_Fee",
            node_label="총보수", score=0.95,
            master_node_id="FUND_Product#3_xxx",
        )
        assert node.master_node_id == "FUND_Product#3_xxx"

    def test_entry_node_master_node_id_default_empty(self):
        from app.models.query import EntryNode
        node = EntryNode(node_id="n1", node_type="FUND_Product",
                         node_label="test", score=0.5)
        assert node.master_node_id == ""


class TestSearchResult:
    def test_search_result_creation(self):
        from app.models.query import EntryNode, SearchBranch, SearchResult
        result = SearchResult(
            entry_nodes=[
                EntryNode(node_id="n1", node_type="FUND_Product",
                          node_label="test", score=0.9)
            ],
            master_node_ids=["n1"],
            branch=SearchBranch.A,
            branch_reason="Entity resolved",
        )
        assert result.branch == SearchBranch.A
        assert len(result.entry_nodes) == 1
        assert result.search_meta == {}
