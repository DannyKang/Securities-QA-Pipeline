"""Stage 1 – Glossary-based query expansion (abbreviations + synonyms)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.models.search import ExpandedQuery

logger = logging.getLogger(__name__)

_GLOSSARY_PATH = Path(__file__).resolve().parent.parent / "data" / "glossary.json"


class GlossaryExpander:
    def __init__(self) -> None:
        self._abbreviations: dict[str, str] = {}
        self._synonyms: dict[str, list[str]] = {}

    def init(self) -> None:
        if not _GLOSSARY_PATH.exists():
            logger.warning("glossary.json not found at %s", _GLOSSARY_PATH)
            return
        with open(_GLOSSARY_PATH, encoding="utf-8") as f:
            data = json.load(f)
        self._abbreviations = data.get("abbreviations", {})
        self._synonyms = data.get("synonyms", {})
        logger.info(
            "Glossary loaded: %d abbreviations, %d synonym groups",
            len(self._abbreviations),
            len(self._synonyms),
        )

    def expand(self, query: str) -> ExpandedQuery:
        expanded = query
        synonyms_applied: list[str] = []
        bm25_synonyms: list[str] = []

        # 1. Abbreviation expansion
        for abbr, full in self._abbreviations.items():
            if abbr in expanded:
                expanded = expanded + f" ({full})"
                synonyms_applied.append(f"{abbr}->{full}")

        # 2. Synonym collection for BM25
        lower_query = query.lower()
        for term, syns in self._synonyms.items():
            if term in lower_query:
                bm25_synonyms.extend(syns)
                synonyms_applied.append(f"{term}->{syns}")

        # 3. Cap expanded text to 3x original length
        max_len = len(query) * 3
        if len(expanded) > max_len:
            expanded = expanded[:max_len]

        return ExpandedQuery(
            original=query,
            expanded=expanded,
            synonyms_applied=synonyms_applied,
            embedding_text=expanded,
            bm25_synonyms=bm25_synonyms,
        )
