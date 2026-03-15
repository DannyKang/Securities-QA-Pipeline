"""HallucinationValidator for Unit 5: 3-Layer 환각 검증."""

from app.models.traversal import Subgraph
from app.models.validation import HallucinationResult, VerifiedClaim


class HallucinationValidator:
    SOURCE_PENALTIES = {
        "template": 0.0,
        "comprehensive_fallback": 0.05,
        "dynamic_validated": 0.05,
        "neighborhood_fallback": 0.10,
        "dynamic_unvalidated": 0.30,
    }

    async def validate(
        self,
        answer_text: str,
        subgraph: Subgraph,
        query_source: str,
        claims: list[VerifiedClaim],
    ) -> HallucinationResult:
        # Layer 1: Query Source Flag
        penalty = self.SOURCE_PENALTIES.get(query_source, 0.30)

        # Layer 2: Claim Verification
        verified = [c for c in claims if c.verified]
        unverified = [c.claim_text for c in claims if not c.verified]
        total = len(verified) + len(unverified)
        coverage = len(verified) / total if total > 0 else 1.0

        # Layer 3: Topological Faithfulness
        topo, connected, total_pairs = self._check_topo_faithfulness(
            verified, subgraph,
        )

        # Final Score
        source_score = 1.0 - penalty
        final_score = source_score * 0.3 + coverage * 0.3 + topo * 0.4
        passed = final_score >= 0.90

        if final_score >= 0.95:
            confidence_label = "high"
        elif final_score >= 0.85:
            confidence_label = "medium"
        else:
            confidence_label = "low"

        return HallucinationResult(
            query_source=query_source,
            source_penalty=penalty,
            verified_claims=verified,
            unverified_claims=unverified,
            source_coverage=coverage,
            topo_faithfulness=topo,
            connected_pairs=connected,
            total_pairs=total_pairs,
            final_score=final_score,
            passed=passed,
            confidence_label=confidence_label,
        )

    def _check_topo_faithfulness(
        self,
        verified_claims: list[VerifiedClaim],
        subgraph: Subgraph,
    ) -> tuple[float, int, int]:
        source_node_ids = list({
            c.source_node_id for c in verified_claims
            if c.source_node_id is not None
        })

        if len(source_node_ids) < 2:
            return 1.0, 0, 0

        edge_pairs: set[tuple[str, str]] = set()
        for edge in subgraph.edges:
            edge_pairs.add((edge.source_node_id, edge.target_node_id))
            edge_pairs.add((edge.target_node_id, edge.source_node_id))

        connected = 0
        total_pairs = 0
        for i in range(len(source_node_ids)):
            for j in range(i + 1, len(source_node_ids)):
                total_pairs += 1
                a, b = source_node_ids[i], source_node_ids[j]
                if (a, b) in edge_pairs:
                    connected += 1

        topo_score = connected / total_pairs if total_pairs > 0 else 1.0
        return topo_score, connected, total_pairs
