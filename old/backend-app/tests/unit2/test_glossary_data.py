"""TDD tests for data/securities_glossary.json structure validation."""

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent / "app" / "data"


class TestGlossaryData:
    def test_json_file_exists(self):
        assert (DATA_DIR / "securities_glossary.json").exists()

    def test_json_is_valid(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        assert isinstance(data, dict)

    def test_has_synonyms_key(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        assert "synonyms" in data

    def test_has_abbreviations_key(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        assert "abbreviations" in data

    def test_synonyms_has_at_least_20_entries(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        assert len(data["synonyms"]) >= 20

    def test_abbreviations_has_11_entries(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        assert len(data["abbreviations"]) == 11

    def test_synonym_values_are_lists(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        for key, val in data["synonyms"].items():
            assert isinstance(val, list), f"synonyms['{key}'] should be a list"

    def test_abbreviation_values_are_strings(self):
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        for key, val in data["abbreviations"].items():
            assert isinstance(val, str), f"abbreviations['{key}'] should be a string"

    def test_key_synonyms_present(self):
        """핵심 증권 용어들이 사전에 존재해야 함."""
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        required = ["수익률", "수수료", "신용등급", "펀드", "포트폴리오", "기준금리"]
        for term in required:
            assert term in data["synonyms"], f"'{term}' missing from synonyms"
