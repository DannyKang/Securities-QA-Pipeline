"""RbacFilter for Unit 6: Security Gateway — 페르소나 기반 접근 통제."""

from app.models.agent import AgentTask, AgentType
from app.models.security import RbacScope
from app.models.traversal import Subgraph

# ── 전체 노드 타입 (23종) ──

ALL_NODE_TYPES: list[str] = [
    # FUND_ (10)
    "FUND_Product", "FUND_Class", "FUND_Fee", "FUND_Risk",
    "FUND_Benchmark", "FUND_Strategy", "FUND_Holding",
    "FUND_Performance", "FUND_Manager", "FUND_Classification",
    # CORP_ (6)
    "CORP_Company", "CORP_Industry", "CORP_CreditRating",
    "CORP_CreditChange", "CORP_FinancialMetric", "CORP_Subsidiary",
    # MACRO_ (7)
    "MACRO_Indicator", "MACRO_Trend", "MACRO_Event",
    "MACRO_CreditSpread", "MACRO_Sector", "MACRO_RatingChange",
    "MACRO_WeeklyReport",
]

# ── investor 접근 가능 노드 타입: FUND_(10) + MACRO_(7) = 17종 ──

INVESTOR_NODE_TYPES: list[str] = [
    nt for nt in ALL_NODE_TYPES if nt.startswith("FUND_") or nt.startswith("MACRO_")
]

# ── 페르소나별 RBAC 스코프 ──

RBAC_SCOPES: dict[str, RbacScope] = {
    "analyst": RbacScope(
        accessible_node_types=ALL_NODE_TYPES,
        accessible_domains=["FUND_", "CORP_", "MACRO_"],
        can_view_trace=True,
        can_view_sources=True,
    ),
    "investor": RbacScope(
        accessible_node_types=INVESTOR_NODE_TYPES,
        accessible_domains=["FUND_", "MACRO_"],
        can_view_trace=True,
        can_view_sources=True,
    ),
    "compliance": RbacScope(
        accessible_node_types=ALL_NODE_TYPES,
        accessible_domains=["FUND_", "CORP_", "MACRO_"],
        can_view_trace=True,
        can_view_sources=True,
    ),
    "presenter": RbacScope(
        accessible_node_types=ALL_NODE_TYPES,
        accessible_domains=["FUND_", "CORP_", "MACRO_"],
        can_view_trace=True,
        can_view_sources=True,
    ),
}

# ── AgentType → 도메인 접두사 매핑 ──

_DOMAIN_MAP: dict[AgentType, str] = {
    AgentType.FUND: "FUND_",
    AgentType.CORP: "CORP_",
    AgentType.MACRO: "MACRO_",
}


class RbacFilter:

    def get_scope(self, persona: str) -> RbacScope:
        """페르소나 → RbacScope 반환. 미등록 시 기본 investor."""
        return RBAC_SCOPES.get(persona, RBAC_SCOPES["investor"])

    def filter_agent_chain(
        self, persona: str, agent_chain: list[AgentTask],
    ) -> list[AgentTask]:
        """Phase 2 에이전트 라우팅 차단 — Information Leakage 방지."""
        scope = self.get_scope(persona)
        allowed_domains = set(scope.accessible_domains)
        return [
            task for task in agent_chain
            if _DOMAIN_MAP.get(task.agent_type, "") in allowed_domains
        ]

    def filter_subgraph(self, persona: str, subgraph: Subgraph) -> Subgraph:
        """Phase 3 서브그래프 필터링 — 2차 방어."""
        scope = self.get_scope(persona)
        allowed_types = set(scope.accessible_node_types)
        filtered_nodes = [
            n for n in subgraph.nodes if n.node_type in allowed_types
        ]
        visible_ids = {n.node_id for n in filtered_nodes}
        filtered_edges = [
            e for e in subgraph.edges
            if e.source_node_id in visible_ids and e.target_node_id in visible_ids
        ]
        return Subgraph(nodes=filtered_nodes, edges=filtered_edges)
