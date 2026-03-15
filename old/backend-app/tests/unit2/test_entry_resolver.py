"""TDD tests for core/entry_resolver.py — Master node resolution + dedup."""

import pytest

from app.models.query import EntryNode, SearchBranch, SearchResult


def _make_entry(node_id, node_type, node_label, master_node_id="", score=1.0):
    return EntryNode(
        node_id=node_id, node_type=node_type, node_label=node_label,
        score=score, text_content=f"{node_type}: {node_label}",
        document_id="doc1", master_node_id=master_node_id,
    )


class TestMasterNodeSelfReference:
    """Behavior 7-1: Master 노드(FUND_Product, CORP_Company, MACRO_Indicator) → 자기 자신."""

    def test_fund_product_returns_own_id(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("FUND_Product#3", "FUND_Product", "미래에셋인디아인프라",
                            master_node_id="FUND_Product#3"),
            ],
            branch=SearchBranch.A, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "FUND_Product#3" in resolved.master_node_ids

    def test_corp_company_returns_own_id(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("CORP_Company#1", "CORP_Company", "대한항공",
                            master_node_id="CORP_Company#1"),
            ],
            branch=SearchBranch.A, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "CORP_Company#1" in resolved.master_node_ids

    def test_macro_indicator_returns_own_id(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("MACRO_Indicator#5", "MACRO_Indicator", "기준금리",
                            master_node_id="MACRO_Indicator#5"),
            ],
            branch=SearchBranch.B, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "MACRO_Indicator#5" in resolved.master_node_ids


class TestChildNodeResolution:
    """Behavior 7-2: Child 노드 → master_node_id 속성으로 해석."""

    def test_fund_fee_resolves_to_parent_master(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("FUND_Fee#3_001", "FUND_Fee", "총보수",
                            master_node_id="FUND_Product#3"),
            ],
            branch=SearchBranch.A, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "FUND_Product#3" in resolved.master_node_ids

    def test_corp_financial_resolves_to_parent_master(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("CORP_Financial#1_001", "CORP_Financial", "2024Q3 재무",
                            master_node_id="CORP_Company#1"),
            ],
            branch=SearchBranch.B, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "CORP_Company#1" in resolved.master_node_ids


class TestFallbackNoMasterId:
    """Behavior 7-3: Fallback — master_node_id 없으면 자기 자신을 master로."""

    def test_empty_master_uses_own_id(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("UNKNOWN_Node#99", "UNKNOWN_Type", "미분류 노드",
                            master_node_id=""),
            ],
            branch=SearchBranch.C, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "UNKNOWN_Node#99" in resolved.master_node_ids

    def test_none_like_master_uses_own_id(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        node = _make_entry("DOC_Node#1", "Document", "투자설명서")
        # master_node_id defaults to ""
        search_result = SearchResult(
            entry_nodes=[node],
            branch=SearchBranch.C, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert "DOC_Node#1" in resolved.master_node_ids


class TestDeduplication:
    """Behavior 7-4: 중복 제거 — 같은 master가 여러 번 나오면 1번만."""

    def test_three_children_same_master_deduped_to_one(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("FUND_Fee#3_001", "FUND_Fee", "총보수",
                            master_node_id="FUND_Product#3", score=0.95),
                _make_entry("FUND_Fee#3_002", "FUND_Fee", "판매수수료",
                            master_node_id="FUND_Product#3", score=0.90),
                _make_entry("FUND_Return#3_001", "FUND_Return", "1년수익률",
                            master_node_id="FUND_Product#3", score=0.85),
            ],
            branch=SearchBranch.B, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert resolved.master_node_ids.count("FUND_Product#3") == 1

    def test_different_masters_kept_separate(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("FUND_Fee#3_001", "FUND_Fee", "총보수",
                            master_node_id="FUND_Product#3", score=0.95),
                _make_entry("FUND_Fee#5_001", "FUND_Fee", "총보수",
                            master_node_id="FUND_Product#5", score=0.90),
                _make_entry("CORP_Financial#1_001", "CORP_Financial", "재무",
                            master_node_id="CORP_Company#1", score=0.85),
            ],
            branch=SearchBranch.B, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert len(resolved.master_node_ids) == 3
        assert "FUND_Product#3" in resolved.master_node_ids
        assert "FUND_Product#5" in resolved.master_node_ids
        assert "CORP_Company#1" in resolved.master_node_ids

    def test_order_preserved_first_seen(self):
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        search_result = SearchResult(
            entry_nodes=[
                _make_entry("FUND_Fee#5_001", "FUND_Fee", "보수",
                            master_node_id="FUND_Product#5", score=0.95),
                _make_entry("FUND_Fee#3_001", "FUND_Fee", "보수",
                            master_node_id="FUND_Product#3", score=0.90),
                _make_entry("FUND_Fee#5_002", "FUND_Fee", "수수료",
                            master_node_id="FUND_Product#5", score=0.85),
            ],
            branch=SearchBranch.B, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert resolved.master_node_ids == ["FUND_Product#5", "FUND_Product#3"]

    def test_entry_nodes_preserved_in_result(self):
        """resolve()는 master_node_ids만 추가하고 entry_nodes는 유지."""
        from app.core.entry_resolver import EntryResolver

        resolver = EntryResolver()
        nodes = [
            _make_entry("FUND_Fee#3_001", "FUND_Fee", "총보수",
                        master_node_id="FUND_Product#3"),
        ]
        search_result = SearchResult(
            entry_nodes=nodes,
            branch=SearchBranch.A, branch_reason="test",
        )
        resolved = resolver.resolve(search_result)
        assert len(resolved.entry_nodes) == 1
        assert resolved.entry_nodes[0].node_id == "FUND_Fee#3_001"
