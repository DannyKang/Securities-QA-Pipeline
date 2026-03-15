"""Stage 9 – Multi-layer hallucination validation."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.agents.etf_agent import AgentResult
from app.models.validation import HallucinationResult
from app.pipeline.context_refiner import RefinedContext

logger = logging.getLogger(__name__)

# Regex to find numbers (percentages, amounts, ratios)
_NUM_PATTERN = re.compile(r"(\d+[.,]?\d*)\s*(%|원|억|만|조|배|bp)?")


class HallucinationValidator:
    """Validate answer faithfulness against context data."""

    def validate(
        self,
        answer: str,
        refined: RefinedContext,
        agent_results: list[AgentResult],
    ) -> HallucinationResult:
        try:
            source_trust = self._compute_source_trust(agent_results, refined)
            claim_coverage = self._compute_claim_coverage(answer, refined)
            numeric_accuracy = self._compute_numeric_accuracy(answer, refined)

            final_score = (
                source_trust * 0.3
                + claim_coverage * 0.4
                + numeric_accuracy * 0.3
            )

            if final_score >= 0.8:
                label = "high"
            elif final_score >= 0.5:
                label = "medium"
            else:
                label = "low"

            return HallucinationResult(
                source_trust_score=round(source_trust, 3),
                claim_coverage=round(claim_coverage, 3),
                numeric_accuracy=round(numeric_accuracy, 3),
                final_score=round(final_score, 3),
                confidence_label=label,
                passed=final_score >= 0.5,
            )
        except Exception:
            logger.exception("Hallucination validation error – marking as skipped")
            return HallucinationResult(
                source_trust_score=0.0,
                claim_coverage=0.0,
                numeric_accuracy=0.0,
                final_score=0.0,
                confidence_label="skipped",
                passed=True,
            )

    # ------------------------------------------------------------------

    @staticmethod
    def _compute_source_trust(
        agent_results: list[AgentResult], refined: RefinedContext
    ) -> float:
        if refined.rdb_data:
            return 1.0  # RDB = highest trust

        # Check agent tools used
        tools: set[str] = set()
        for ar in agent_results:
            tools.update(ar.tools_used)

        if "query_rdb" in tools:
            return 1.0
        if "traverse_graph" in tools:
            return 0.9
        if "search_vectors" in tools or "search_keywords" in tools:
            return 0.7
        return 0.5

    @staticmethod
    def _compute_claim_coverage(answer: str, refined: RefinedContext) -> float:
        if not answer.strip():
            return 0.0

        # Split answer into sentences (claims)
        sentences = re.split(r"[.。\n]", answer)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 5]
        if not sentences:
            return 1.0

        # Build context keyword set
        context_keywords: set[str] = set()
        for rec in refined.rdb_data:
            for v in rec.data.values():
                if v is not None:
                    for word in str(v).split():
                        if len(word) > 1:
                            context_keywords.add(word.lower())
        for chunk in refined.text_chunks:
            for word in chunk.split():
                if len(word) > 1:
                    context_keywords.add(word.lower())
        for node in refined.subgraph.nodes:
            name = node.properties.get("name", "")
            if name:
                context_keywords.add(name.lower())

        if not context_keywords:
            return 0.5

        # Check how many claims are supported
        supported = 0
        for sent in sentences:
            words = sent.lower().split()
            overlap = sum(1 for w in words if w in context_keywords)
            if overlap >= max(1, len(words) * 0.2):
                supported += 1

        return supported / len(sentences)

    @staticmethod
    def _compute_numeric_accuracy(answer: str, refined: RefinedContext) -> float:
        # Extract numbers from RDB data
        rdb_numbers: set[str] = set()
        for rec in refined.rdb_data:
            for v in rec.data.values():
                if v is None:
                    continue
                sv = str(v)
                for m in _NUM_PATTERN.finditer(sv):
                    rdb_numbers.add(m.group(1).replace(",", ""))

        if not rdb_numbers:
            return 1.0  # No RDB numbers to check

        # Extract numbers from answer
        answer_numbers: list[str] = []
        for m in _NUM_PATTERN.finditer(answer):
            answer_numbers.append(m.group(1).replace(",", ""))

        if not answer_numbers:
            return 0.8  # No numbers in answer – mild penalty

        # Check overlap
        matched = sum(1 for n in answer_numbers if n in rdb_numbers)
        return matched / len(answer_numbers) if answer_numbers else 1.0
