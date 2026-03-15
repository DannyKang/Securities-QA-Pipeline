"""BaseAgent ABC for Unit 3: Multi-Agent Orchestration."""

from abc import ABC, abstractmethod

from app.models.agent import AgentResult, AgentTask, AgentType
from app.models.traversal import SubgraphEdge

DOMAIN_NODE_LABELS: dict[str, list[str]] = {
    "FUND_": [
        "FUND_Product", "FUND_Class", "FUND_Fee", "FUND_Risk",
        "FUND_Benchmark", "FUND_Strategy", "FUND_Holding",
        "FUND_Performance", "FUND_Manager", "FUND_Classification",
        "FUND_RiskFactor", "FUND_CostProjection", "FUND_HedgePolicy",
        "FUND_ProductFamily",
    ],
    "CORP_": [
        "CORP_Company", "CORP_Industry", "CORP_CreditRating",
        "CORP_CreditChange", "CORP_FinancialMetric", "CORP_Subsidiary",
        "CORP_OperationalMetric",
    ],
    "MACRO_": [
        "MACRO_Indicator", "MACRO_Trend", "MACRO_Event",
        "MACRO_CreditSpread", "MACRO_Sector", "MACRO_RatingChange",
        "MACRO_WeeklyReport", "MACRO_Strategy", "MACRO_InvestorFlow",
    ],
}


class BaseAgent(ABC):
    namespace: str
    agent_type: AgentType
    max_retry: int = 3

    @abstractmethod
    async def process_request(self, task: AgentTask) -> AgentResult:
        """에이전트 메인 처리 루프."""

    def _filter_entry_nodes(self, task: AgentTask) -> list[str]:
        """자신의 네임스페이스에 해당하는 entry_node_ids만 필터."""
        return [nid for nid in task.entry_node_ids if nid.startswith(self.namespace)]

    def _build_namespace_query(self, master_node_id: str) -> str:
        """네임스페이스 격리 Gremlin 쿼리 생성."""
        labels = DOMAIN_NODE_LABELS.get(self.namespace, [])
        label_str = ",".join(f"'{lbl}'" for lbl in labels)
        return (
            f"g.V('{master_node_id}')"
            f".union("
            f"identity().valueMap(true),"
            f"bothE().otherV().hasLabel({label_str}).valueMap(true)"
            f")"
        )

    def _build_edge_query(self, node_ids: list[str]) -> str:
        """수집된 노드 간 엣지 Gremlin 쿼리 생성."""
        if not node_ids:
            return ""
        id_str = ",".join(f"'{nid}'" for nid in node_ids)
        return (
            f"g.V({id_str}).bothE()"
            f".where(otherV().hasId({id_str}))"
            f".dedup()"
            f".project('eid','elabel','src','tgt')"
            f".by(T.id).by(T.label).by(outV().id()).by(inV().id())"
        )

    async def _query_edges(self, neptune, node_ids: list[str]) -> list[SubgraphEdge]:
        """수집된 노드 간 엣지 조회."""
        if len(node_ids) < 2:
            return []
        query = self._build_edge_query(node_ids)
        if not query:
            return []
        raw = await neptune.execute(query)
        edges: list[SubgraphEdge] = []
        seen: set[str] = set()
        for item in raw:
            eid = str(item.get("eid", ""))
            if eid in seen:
                continue
            seen.add(eid)
            edges.append(SubgraphEdge(
                edge_id=eid,
                edge_type=str(item.get("elabel", "")),
                source_node_id=str(item.get("src", "")),
                target_node_id=str(item.get("tgt", "")),
            ))
        return edges
