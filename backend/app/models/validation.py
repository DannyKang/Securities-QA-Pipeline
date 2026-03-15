"""Hallucination validation result models."""

from __future__ import annotations

from pydantic import BaseModel


class HallucinationResult(BaseModel):
    source_trust_score: float = 0.0
    claim_coverage: float = 0.0
    numeric_accuracy: float = 0.0
    final_score: float = 0.0
    confidence_label: str = "low"  # high | medium | low | skipped
    passed: bool = False
