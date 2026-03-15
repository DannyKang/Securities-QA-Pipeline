"""TDD tests for core/glossary_expander.py — abbreviation, synonym split, length limit."""


class TestAbbreviationExpansion:
    """Behavior 3-1: 약어 확장."""

    def test_etf_expanded_to_full_name(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("ETF 수수료")
        assert "상장지수펀드" in result.expanded

    def test_abbreviation_recorded_in_synonyms_applied(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("ETF 수수료")
        abbr_entries = [s for s in result.synonyms_applied if s["original"] == "ETF"]
        assert len(abbr_entries) >= 1


class TestSynonymSplit:
    """Behavior 3-2: k-NN embedding_text vs BM25 bm25_synonyms 분리."""

    def test_bm25_synonyms_collected_separately(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("수수료 알려줘")
        assert len(result.bm25_synonyms) > 0
        # BM25 synonyms should NOT be the original term
        assert "수수료" not in result.bm25_synonyms

    def test_embedding_text_contains_synonym(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("수수료 알려줘")
        # embedding_text should include at least one synonym appended
        assert len(result.embedding_text) > len(result.expanded)

    def test_original_preserved(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("수수료 알려줘")
        assert result.original == "수수료 알려줘"

    def test_no_synonym_for_unknown_term(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        result = ge.expand("아무거나 질문")
        assert result.bm25_synonyms == []
        assert result.embedding_text == result.expanded


class TestLengthLimit:
    """Behavior 3-3: embedding_text 원문 3배 초과 시 잘라냄."""

    def test_embedding_text_limited_to_3x_original(self):
        from app.core.glossary_expander import GlossaryExpander
        ge = GlossaryExpander()
        # Short query with many synonym matches
        result = ge.expand("수익률 수수료 신용등급 포트폴리오 변동성")
        max_len = len(result.original) * 3
        assert len(result.embedding_text) <= max_len
