"""Validation models for Unit 5: Self-Healing Validator."""

from pydantic import BaseModel


class VerifiedClaim(BaseModel):
    claim_text: str
    source_node_id: str | None = None
    source_text: str | None = None
    verified: bool


class HallucinationResult(BaseModel):
    # Layer 1: Query Source Flag
    query_source: str
    source_penalty: float

    # Layer 2: Claim Extraction & Verification
    verified_claims: list[VerifiedClaim] = []
    unverified_claims: list[str] = []
    source_coverage: float

    # Layer 3: Topological Faithfulness
    topo_faithfulness: float
    connected_pairs: int
    total_pairs: int

    # Overall
    final_score: float
    passed: bool
    confidence_label: str
