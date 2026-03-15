"""Phase 2.5: Cross-Domain Entity Resolution — deterministic rule-based merging."""

import logging
import unicodedata
import uuid

from app.models.document import (
    EdgeRecord,
    ExtractionResult,
    NodeRecord,
    ResolutionResult,
)
from app.models.tbox import EdgeType, NodeType

logger = logging.getLogger("pipeline.resolver")

# Industry -> Sector mapping table (MVP: only mappings appearing in 6 documents)
INDUSTRY_SECTOR_MAP = {
    "항공운송업": "회사채",
    "철강업": "회사채",
    "금융업": "여전채",
    "증권업": "여전채",
    "보험업": "여전채",
    "건설업": "회사채",
    "화학업": "회사채",
    "자동차업": "회사채",
    "전기전자업": "회사채",
    "통신업": "회사채",
    "유틸리티": "공사채",
}


def _normalize(name: str) -> str:
    """Normalize a name for matching: NFC, strip, lowercase, spaces to underscore."""
    return unicodedata.normalize("NFC", name).strip().replace(" ", "_").lower()


def _levenshtein(a: str, b: str) -> int:
    """Simple Levenshtein distance for fuzzy matching."""
    if len(a) < len(b):
        return _levenshtein(b, a)
    if len(b) == 0:
        return len(a)
    prev_row = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr_row = [i + 1]
        for j, cb in enumerate(b):
            cost = 0 if ca == cb else 1
            curr_row.append(min(
                prev_row[j + 1] + 1,
                curr_row[j] + 1,
                prev_row[j] + cost,
            ))
        prev_row = curr_row
    return prev_row[-1]


class EntityResolver:

    def resolve(
        self, extractions: list[ExtractionResult]
    ) -> tuple[list[NodeRecord], list[EdgeRecord], ResolutionResult]:
        """Merge nodes across documents and auto-generate bridge edges."""
        logger.info("Phase 2.5: Resolving entities across %d documents", len(extractions))

        # Collect all nodes and edges
        node_map: dict[str, NodeRecord] = {}
        all_edges: list[EdgeRecord] = []
        merge_count = 0
        conflict_log: list[str] = []

        for extraction in extractions:
            for node in extraction.nodes:
                if node.node_id in node_map:
                    # Merge: current document properties take priority
                    existing = node_map[node.node_id]
                    merged_props = {**existing.properties, **node.properties}
                    node_map[node.node_id] = NodeRecord(
                        node_id=node.node_id,
                        node_type=node.node_type,
                        properties=merged_props,
                    )
                    merge_count += 1
                    conflict_log.append(
                        f"Merged {node.node_id} from {extraction.document_id}"
                    )
                else:
                    node_map[node.node_id] = node
            all_edges.extend(extraction.edges)

        # Build lookup indices for bridge edge generation
        nodes_by_type: dict[str, list[NodeRecord]] = {}
        for node in node_map.values():
            type_key = node.node_type.value
            if type_key not in nodes_by_type:
                nodes_by_type[type_key] = []
            nodes_by_type[type_key].append(node)

        bridge_edges: list[EdgeRecord] = []

        # 1. REFERS_TO: FUND_Holding.company_name -> CORP_Company.name
        holdings = nodes_by_type.get("FUND_Holding", [])
        companies = nodes_by_type.get("CORP_Company", [])
        company_name_map = {
            _normalize(c.properties.get("name", "")): c for c in companies
        }
        for holding in holdings:
            holding_name = _normalize(holding.properties.get("company_name", ""))
            if not holding_name:
                continue
            if holding_name in company_name_map:
                company = company_name_map[holding_name]
                bridge_edges.append(EdgeRecord(
                    edge_id=str(uuid.uuid4()),
                    edge_type=EdgeType.REFERS_TO,
                    source_node_id=holding.node_id,
                    target_node_id=company.node_id,
                    properties={"confidence": 1.0, "match_type": "exact"},
                ))
            else:
                # Fuzzy match
                for norm_name, company in company_name_map.items():
                    if _levenshtein(holding_name, norm_name) <= 2:
                        bridge_edges.append(EdgeRecord(
                            edge_id=str(uuid.uuid4()),
                            edge_type=EdgeType.REFERS_TO,
                            source_node_id=holding.node_id,
                            target_node_id=company.node_id,
                            properties={"confidence": 0.7, "match_type": "fuzzy"},
                        ))
                        conflict_log.append(
                            f"Fuzzy bridge REFERS_TO: {holding.node_id} -> {company.node_id}"
                        )
                        break

        # 2. MENTIONS: MACRO_WeeklyReport -> CORP_Company
        reports = nodes_by_type.get("MACRO_WeeklyReport", [])
        for report in reports:
            report_text = report.properties.get("source_text", "")
            for company in companies:
                company_name = company.properties.get("name", "")
                if company_name and company_name in report_text:
                    bridge_edges.append(EdgeRecord(
                        edge_id=str(uuid.uuid4()),
                        edge_type=EdgeType.MENTIONS,
                        source_node_id=report.node_id,
                        target_node_id=company.node_id,
                        properties={"confidence": 0.9, "match_type": "text_mention"},
                    ))

        # 3. MAPPED_TO: CORP_Industry -> MACRO_Sector
        industries = nodes_by_type.get("CORP_Industry", [])
        sectors = nodes_by_type.get("MACRO_Sector", [])
        sector_name_map = {
            _normalize(s.properties.get("sector_name", "")): s for s in sectors
        }
        for industry in industries:
            industry_name = industry.properties.get("industry_name", "")
            mapped_sector_name = INDUSTRY_SECTOR_MAP.get(industry_name)
            if mapped_sector_name:
                norm_sector = _normalize(mapped_sector_name)
                if norm_sector in sector_name_map:
                    sector = sector_name_map[norm_sector]
                    bridge_edges.append(EdgeRecord(
                        edge_id=str(uuid.uuid4()),
                        edge_type=EdgeType.MAPPED_TO,
                        source_node_id=industry.node_id,
                        target_node_id=sector.node_id,
                        properties={"confidence": 1.0, "match_type": "mapping_table"},
                    ))

        # 4. CORRESPONDS_TO: MACRO_RatingChange -> CORP_CreditChange
        rating_changes = nodes_by_type.get("MACRO_RatingChange", [])
        credit_changes = nodes_by_type.get("CORP_CreditChange", [])
        for rc in rating_changes:
            rc_company = _normalize(rc.properties.get("company_name", ""))
            rc_date = rc.properties.get("change_date", "")
            for cc in credit_changes:
                cc_company = _normalize(cc.properties.get("company_name", ""))
                cc_date = cc.properties.get("change_date", "")
                if rc_company == cc_company and rc_date and rc_date == cc_date:
                    bridge_edges.append(EdgeRecord(
                        edge_id=str(uuid.uuid4()),
                        edge_type=EdgeType.CORRESPONDS_TO,
                        source_node_id=rc.node_id,
                        target_node_id=cc.node_id,
                        properties={"confidence": 1.0, "match_type": "company_date"},
                    ))

        all_edges.extend(bridge_edges)

        # Deduplicate edges by (edge_type, source, target)
        seen_edges: set[tuple[str, str, str]] = set()
        unique_edges: list[EdgeRecord] = []
        for edge in all_edges:
            key = (edge.edge_type.value, edge.source_node_id, edge.target_node_id)
            if key not in seen_edges:
                seen_edges.add(key)
                unique_edges.append(edge)

        resolution = ResolutionResult(
            merged_node_count=merge_count,
            bridge_edges_created=len(bridge_edges),
            conflict_log=conflict_log,
        )

        logger.info(
            "Phase 2.5 result: %d total nodes, %d total edges, %d merged, %d bridges",
            len(node_map), len(unique_edges), merge_count, len(bridge_edges),
        )
        return list(node_map.values()), unique_edges, resolution
