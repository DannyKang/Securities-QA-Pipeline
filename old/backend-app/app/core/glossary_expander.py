"""Stage 1: Securities domain glossary expansion for improved recall."""

import json
import logging
from pathlib import Path

from app.models.query import ExpandedQuery

logger = logging.getLogger("graphrag.glossary")

DATA_DIR = Path(__file__).parent.parent / "data"


class GlossaryExpander:

    def __init__(self) -> None:
        with open(DATA_DIR / "securities_glossary.json", encoding="utf-8") as f:
            data = json.load(f)
        self._synonyms: dict[str, list[str]] = data.get("synonyms", {})
        self._abbreviations: dict[str, str] = data.get("abbreviations", {})

    def expand(self, query: str) -> ExpandedQuery:
        expanded = query
        synonyms_applied: list[dict] = []
        bm25_synonyms: list[str] = []

        # 1. Abbreviation expansion (in-place replacement)
        for abbr, full in self._abbreviations.items():
            if abbr in expanded:
                expanded = expanded.replace(abbr, full)
                synonyms_applied.append({"original": abbr, "expanded": full})

        # 2. Synonym collection
        embedding_parts: list[str] = [expanded]
        for term, syns in self._synonyms.items():
            if term in expanded:
                for syn in syns:
                    if syn not in expanded:
                        embedding_parts.append(syn)
                        bm25_synonyms.append(syn)
                        synonyms_applied.append({"original": term, "expanded": syn})
                        break

        # 3. Build embedding_text with length limit (3x original)
        embedding_text = " ".join(embedding_parts)
        max_len = len(query) * 3
        if len(embedding_text) > max_len:
            embedding_text = embedding_text[:max_len]

        return ExpandedQuery(
            original=query,
            expanded=expanded,
            synonyms_applied=synonyms_applied,
            embedding_text=embedding_text,
            bm25_synonyms=bm25_synonyms,
        )
