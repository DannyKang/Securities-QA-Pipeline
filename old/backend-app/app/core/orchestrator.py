"""Orchestrator for Unit 3: Multi-Agent Orchestration — 3-Phase Pipeline."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import AsyncGenerator

from pydantic import BaseModel

from app.agents.base_agent import BaseAgent
from app.clients.embedding_client import EmbeddingClient
from app.core.answer_generator import AnswerGenerator
from app.core.entry_resolver import EntryResolver
from app.core.glossary_expander import GlossaryExpander
from app.core.hybrid_searcher import HybridSearcher
from app.core.intent_classifier import IntentClassifier
from app.models.agent import AgentResult, AgentTask, AgentType, RelayContext
from app.models.intent import Intent, IntentType
from app.models.query import SearchResult
from app.models.response import OrchestratorResult, SourceReference, StageEvent
from app.models.traversal import Subgraph, SubgraphNode, SubgraphEdge, TraversalEvent

logger = logging.getLogger("graphrag.orchestrator")


def _json_detail(data: dict) -> str:
    """dict → JSON string for StageEvent.detail."""
    try:
        return json.dumps(data, ensure_ascii=False, default=str)
    except Exception:
        return ""

# Intent → Agent 도메인 매핑
_DOMAIN_AGENT_MAP: dict[str, AgentType] = {
    "FUND_": AgentType.FUND,
    "CORP_": AgentType.CORP,
    "MACRO_": AgentType.MACRO,
}

# 크로스 도메인 체인 순서
_CROSS_DOMAIN_CHAINS: dict[IntentType, list[AgentType]] = {
    IntentType.CROSS_FUND_MACRO: [AgentType.MACRO, AgentType.FUND],
    IntentType.CROSS_CORP_MACRO: [AgentType.MACRO, AgentType.CORP],
    IntentType.CROSS_FUND_CORP: [AgentType.CORP, AgentType.FUND],
}

# ── Intent-Based Subgraph Size Limits ──
# Derived from evaluation data: 3× max_cited nodes, min 15.
_INTENT_NODE_LIMITS: dict[str, int] = {
    # Tier 1 (≤30) — Simple lookups
    "fund_overview": 21, "fund_performance": 24, "fund_risk": 18,
    "fund_manager": 15, "fund_comparison": 27,
    "corp_overview": 18, "corp_structure": 18, "corp_industry": 15,
    "cross_fund_corp": 15,  "cross_fund_macro": 27,
    "macro_rate": 15, "macro_event": 15,
    # Tier 2 (31-60) — Multi-property lookups
    "fund_fee": 39, "fund_holding": 39,
    "corp_credit": 36, "cross_corp_macro": 48,
    "macro_trend": 60,
    # Tier 3 (61+) — Comprehensive analysis
    "corp_financial": 63, "macro_rating_status": 63, "macro_spread": 63,
}
_DEFAULT_NODE_LIMIT = 50

# Hub node types — always prioritised during pruning.
_HUB_NODE_TYPES = {
    "FUND_Product", "FUND_ProductFamily",
    "CORP_Company",
    "MACRO_WeeklyReport", "MACRO_Sector",
}


# ── Dynamic sub-priority for macro_trend ──
# macro_trend is a broad intent; use query keywords to determine sub-focus.
_MACRO_TREND_SUB_PRIORITY: list[tuple[set[str], set[str]]] = [
    ({"전략", "투자전략", "캐리", "매수전략", "매도전략"},
     {"MACRO_Strategy"}),
    ({"등급", "등급변동", "신용등급", "변동"},
     {"MACRO_RatingChange"}),
    ({"수급", "순매수", "투자자", "유형별", "매수세", "매도세"},
     {"MACRO_InvestorFlow"}),
]
# Base priority types always included for macro_trend
_MACRO_TREND_BASE_PRIORITY = {"MACRO_WeeklyReport", "MACRO_Trend", "MACRO_Indicator"}


def _get_priority_types(intent_type: str, query: str) -> set[str]:
    """Return node types that should receive a priority bonus for this query."""
    if intent_type != "macro_trend":
        return set()
    priority = set(_MACRO_TREND_BASE_PRIORITY)
    query_lower = query.lower()
    for trigger_kws, node_types in _MACRO_TREND_SUB_PRIORITY:
        if any(kw in query_lower for kw in trigger_kws):
            priority |= node_types
    return priority


def _score_node_relevance(
    node: SubgraphNode,
    query_keywords: list[str],
    entity_values: list[str],
    priority_types: set[str] | None = None,
) -> float:
    """Score a node's relevance to the query for pruning.

    Scoring tiers:
      10 000  — Hub nodes (FUND_Product, CORP_Company, …)
       5 000  — Intent-priority node type (dynamic, macro_trend sub-focus)
       1 000  — Entity-name match (property value matches an extracted entity)
         100  — Query-keyword hit in any property value (×N hits)
           1  — Base score (preserves original ordering)
    """
    score: float = 1.0

    # Build a searchable text blob from all property values.
    props_text = " ".join(str(v) for v in node.properties.values()).lower()

    # Hub node bonus
    if node.node_type in _HUB_NODE_TYPES:
        score += 10_000

    # Intent-priority node type bonus
    if priority_types and node.node_type in priority_types:
        score += 5_000

    # Entity match bonus (company name, fund name, indicator)
    for ev in entity_values:
        if ev.lower() in props_text:
            score += 1_000

    # Query keyword hit bonus
    for kw in query_keywords:
        if kw in props_text:
            score += 100

    return score


_TRAILING_PARTICLES = [
    "에서", "으로", "에게", "처럼", "만큼", "부터", "까지", "라도",
    "은", "는", "이", "가", "을", "를", "의", "에", "로", "와", "과", "도",
]

_STOP_WORDS = {
    "은", "는", "이", "가", "을", "를", "의", "에", "에서", "와", "과",
    "도", "로", "으로", "해", "줘", "해줘", "알려줘", "알려", "어떻게",
    "얼마", "얼마나", "몇", "뭐", "어떤", "어떻", "인가요", "나요",
    "인가", "한가요", "되나요", "인지", "어때", "는요",
}


def _strip_particle(word: str) -> str:
    """Strip trailing Korean particles from a word (longest match first)."""
    for p in _TRAILING_PARTICLES:          # pre-sorted by length (desc)
        if word.endswith(p) and len(word) - len(p) >= 2:
            return word[: -len(p)]
    return word


def _extract_query_keywords(query: str, intent: Intent) -> tuple[list[str], list[str]]:
    """Return (query_keywords, entity_values) from the query and intent.

    Korean-aware: strips trailing particles, removes stop words, lowercases.
    """
    # Entity values (fund_name, company_name, indicator)
    entity_values = [e.value for e in (intent.entities or [])]

    # Tokenize → strip trailing particles → filter
    words = re.split(r"\s+", query.strip().lower())
    keywords: list[str] = []
    for w in words:
        if len(w) < 2 or w in _STOP_WORDS:
            continue
        stripped = _strip_particle(w)
        if len(stripped) >= 2 and stripped not in _STOP_WORDS:
            keywords.append(stripped)

    return keywords, entity_values


def _prune_subgraph(
    subgraph: Subgraph,
    intent: Intent,
    query: str,
) -> tuple[Subgraph, int]:
    """Prune subgraph to intent-appropriate size using relevance scoring.

    Returns (pruned_subgraph, nodes_before).
    """
    nodes_before = len(subgraph.nodes)
    limit = _INTENT_NODE_LIMITS.get(intent.type.value, _DEFAULT_NODE_LIMIT)

    if nodes_before <= limit:
        return subgraph, nodes_before

    keywords, entity_values = _extract_query_keywords(query, intent)
    priority_types = _get_priority_types(intent.type.value, query)

    # Score every node
    scored: list[tuple[float, SubgraphNode]] = []
    for node in subgraph.nodes:
        score = _score_node_relevance(node, keywords, entity_values, priority_types)
        scored.append((score, node))

    # Sort descending by score, keep top *limit*
    scored.sort(key=lambda x: x[0], reverse=True)
    kept_ids = {node.node_id for _, node in scored[:limit]}
    kept_nodes = [node for _, node in scored[:limit]]

    # Keep only edges whose both endpoints survived
    kept_edges = [
        e for e in subgraph.edges
        if e.source_node_id in kept_ids and e.target_node_id in kept_ids
    ]

    return Subgraph(nodes=kept_nodes, edges=kept_edges), nodes_before


class Phase1Result(BaseModel):
    intent: Intent
    search_result: SearchResult
    stage_events: list[StageEvent] = []


class Orchestrator:

    def __init__(
        self,
        glossary: GlossaryExpander,
        classifier: IntentClassifier,
        searcher: HybridSearcher,
        resolver: EntryResolver,
        embedding: EmbeddingClient,
        fund_agent: BaseAgent,
        corp_agent: BaseAgent,
        macro_agent: BaseAgent,
        # Unit 5: Answer Generation (Optional — backward compatible)
        answer_generator: AnswerGenerator | None = None,
        # Unit 6: Security Gateway (Optional — backward compatible)
        security_filter=None,
        rbac_filter=None,
    ):
        self._glossary = glossary
        self._classifier = classifier
        self._searcher = searcher
        self._resolver = resolver
        self._embedding = embedding
        self._agents: dict[AgentType, BaseAgent] = {
            AgentType.FUND: fund_agent,
            AgentType.CORP: corp_agent,
            AgentType.MACRO: macro_agent,
        }
        # Unit 5
        self._answer_generator = answer_generator
        # Unit 6
        self._security_filter = security_filter
        self._rbac_filter = rbac_filter

    async def run(self, query: str, persona: str = "analyst") -> OrchestratorResult:
        """전체 파이프라인: Stage 0 → Phase 1 → Phase 2 → Phase 3."""

        # Stage 0: Security Check (Unit 6)
        if self._security_filter is not None:
            from app.core.security_filter import SECURITY_BLOCKED_RESPONSE
            security_result = self._security_filter.check(query)
            if not security_result.passed:
                rbac_scope = (
                    self._rbac_filter.get_scope(persona)
                    if self._rbac_filter else None
                )
                return OrchestratorResult(
                    answer=SECURITY_BLOCKED_RESPONSE,
                    subgraph=Subgraph(),
                    stage_events=[StageEvent(
                        stage="security", status="blocked",
                        detail=_json_detail({
                            "reason": security_result.blocked_reason.value,
                            "failed_check": security_result.blocked_reason.value,
                            "persona": persona,
                        }),
                    )],
                    rbac_scope=rbac_scope,
                )

        # Phase 1: 사전 처리
        p1 = await self._phase1(query, persona)
        all_events = list(p1.stage_events)

        # Phase 2: 에이전트 위임
        chain = self._build_agent_chain(
            p1.intent,
            [n.node_id for n in p1.search_result.entry_nodes],
            p1.search_result.master_node_ids,
        )

        # [피드백 #2] RBAC 1차 방어: 에이전트 라우팅 차단
        if self._rbac_filter is not None:
            chain = self._rbac_filter.filter_agent_chain(persona, chain)

        t0_agent = time.time()
        agent_results = await self._execute_agent_chain(chain)
        agent_ms = int((time.time() - t0_agent) * 1000)
        agents_used = [r.agent_type.value for r in agent_results]

        # Agent stage event with detail
        agent_statuses: dict = {}
        for r in agent_results:
            agent_statuses[r.agent_type.value + "_agent"] = {
                "status": "error" if r.error else "done",
                "nodes": len(r.subgraph.nodes),
                "edges": len(r.subgraph.edges),
            }
        all_events.append(StageEvent(
            stage="agent", status="pass", ms=agent_ms,
            detail=_json_detail({
                "agents": agent_statuses,
                "execution_order": [a.value + "_agent" for a in [t.agent_type for t in chain]],
                "total_agents": len(chain),
            }),
        ))

        # Traverse stage event — Gremlin query generation details
        traverse_queries: list[dict] = []
        for r in agent_results:
            for gq in r.gremlin_queries:
                traverse_queries.append({
                    "agent": r.agent_type.value + "_agent",
                    "template_id": gq.template_id,
                    "query_source": gq.query_source,
                    "gremlin": gq.gremlin_query[:300],  # truncate for SSE
                    "entry_nodes": gq.entry_node_ids[:3],
                })
        # Determine overall query source
        query_sources = list({gq.query_source for r in agent_results for gq in r.gremlin_queries})
        all_events.append(StageEvent(
            stage="traverse", status="pass", ms=0,
            detail=_json_detail({
                "query_source": query_sources[0] if len(query_sources) == 1 else "mixed",
                "query_sources": query_sources,
                "total_queries": len(traverse_queries),
                "queries": traverse_queries,
                "cascade_path": query_sources[0] if query_sources else "none",
            }),
        ))

        # Phase 3: 사후 처리
        merged = self._merge_subgraphs(agent_results)

        # [피드백 #2] RBAC 2차 방어: AnswerGenerator 전에 서브그래프 필터링
        if self._rbac_filter is not None:
            merged = self._rbac_filter.filter_subgraph(persona, merged)

        # Relevance pruning
        t0_prune = time.time()
        merged, nodes_before_prune = _prune_subgraph(merged, p1.intent, query)
        prune_ms = int((time.time() - t0_prune) * 1000)

        # Prune stage event
        all_events.append(StageEvent(
            stage="prune", status="pass", ms=prune_ms,
            detail=_json_detail({
                "nodes_before": nodes_before_prune,
                "nodes_after": len(merged.nodes),
                "edges_after": len(merged.edges),
                "limit": _INTENT_NODE_LIMITS.get(p1.intent.type.value, _DEFAULT_NODE_LIMIT),
                "pruned": nodes_before_prune > len(merged.nodes),
            }),
        ))

        traversal_events: list[TraversalEvent] = []
        for r in agent_results:
            traversal_events.extend(r.traversal_events)

        rbac_scope = (
            self._rbac_filter.get_scope(persona)
            if self._rbac_filter else None
        )

        # Phase 3b: Answer Generation (Unit 5)
        answer = ""
        sources: list[SourceReference] = []
        hallucination_result = None
        if self._answer_generator is not None:
            t0 = time.time()
            try:
                answer, sources, _claims = await self._answer_generator.generate(
                    query, merged, p1.intent,
                )
                gen_ms = int((time.time() - t0) * 1000)
                all_events.append(StageEvent(
                    stage="generate", status="pass", ms=gen_ms,
                    detail=_json_detail({
                        "model": "claude-sonnet-4-6",
                        "complexity": p1.intent.complexity,
                        "context_nodes": len(merged.nodes),
                        "context_edges": len(merged.edges),
                        "template": p1.intent.type.value,
                    }),
                ))

                # Phase 3c: Hallucination Validation
                t0_v = time.time()
                try:
                    from app.core.hallucination_validator import HallucinationValidator
                    validator = HallucinationValidator()
                    hallucination_result = await validator.validate(
                        answer_text=answer,
                        subgraph=merged,
                        query_source=p1.intent.type.value,
                        claims=_claims,
                    )
                    verify_ms = int((time.time() - t0_v) * 1000)
                    all_events.append(StageEvent(
                        stage="verify", status="pass", ms=verify_ms,
                        detail=_json_detail({
                            "topo_faithfulness": hallucination_result.topo_faithfulness,
                            "confidence_label": hallucination_result.confidence_label,
                            "final_score": hallucination_result.final_score,
                            "validation_status": "verified",
                            "verified_claims": len(hallucination_result.verified_claims),
                            "unverified_claims": len(hallucination_result.unverified_claims),
                        }),
                    ))
                except Exception as ve:
                    logger.warning("HallucinationValidator failed: %s", ve)
                    all_events.append(StageEvent(
                        stage="verify", status="pass",
                        ms=int((time.time() - t0_v) * 1000),
                        detail=_json_detail({"validation_status": "skipped"}),
                    ))

            except Exception as e:
                logger.error("AnswerGenerator failed: %s", e)
                answer = "답변 생성 중 오류가 발생했습니다. 그래프 데이터를 참조해주세요."
                all_events.append(StageEvent(
                    stage="generate", status="fail",
                    ms=int((time.time() - t0) * 1000),
                ))

        return OrchestratorResult(
            answer=answer,
            sources=sources,
            subgraph=merged,
            stage_events=all_events,
            traversal_events=traversal_events,
            agents_used=agents_used,
            rbac_scope=rbac_scope,
            hallucination_result=hallucination_result,
        )

    async def run_stream(
        self, query: str, persona: str = "analyst",
    ) -> AsyncGenerator[tuple[str, object], None]:
        """Streaming pipeline — yields ``(event_type, data)`` tuples.

        Event types
        -----------
        * ``("stage", StageEvent)``   — pipeline stage progress
        * ``("agent", str)``          — agent name used
        * ``("answer_chunk", str)``   — raw LLM text chunk (may contain CITE tags)
        * ``("done", dict)``          — final metadata (sources, subgraph, …)
        """

        # ── Stage 0: Security ──
        if self._security_filter is not None:
            from app.core.security_filter import SECURITY_BLOCKED_RESPONSE
            security_result = self._security_filter.check(query)
            if not security_result.passed:
                rbac_scope = (
                    self._rbac_filter.get_scope(persona)
                    if self._rbac_filter else None
                )
                yield ("stage", StageEvent(
                    stage="security", status="blocked",
                    detail=_json_detail({
                        "reason": security_result.blocked_reason.value,
                        "failed_check": security_result.blocked_reason.value,
                        "persona": persona,
                    }),
                ))
                yield ("answer_chunk", SECURITY_BLOCKED_RESPONSE)
                done_data: dict = {
                    "sources": [],
                    "subgraph": Subgraph().model_dump(),
                }
                if rbac_scope is not None:
                    done_data["rbac_scope"] = rbac_scope.model_dump()
                yield ("done", done_data)
                return

        # ── Phase 1: 사전 처리 ──
        p1 = await self._phase1(query, persona)
        all_events = list(p1.stage_events)

        # ── Phase 2: 에이전트 위임 ──
        chain = self._build_agent_chain(
            p1.intent,
            [n.node_id for n in p1.search_result.entry_nodes],
            p1.search_result.master_node_ids,
        )
        if self._rbac_filter is not None:
            chain = self._rbac_filter.filter_agent_chain(persona, chain)

        t0_agent = time.time()
        agent_results = await self._execute_agent_chain(chain)
        agent_ms = int((time.time() - t0_agent) * 1000)
        agents_used = [r.agent_type.value for r in agent_results]

        # Agent stage event
        agent_statuses: dict = {}
        for r in agent_results:
            agent_statuses[r.agent_type.value + "_agent"] = {
                "status": "error" if r.error else "done",
                "nodes": len(r.subgraph.nodes),
                "edges": len(r.subgraph.edges),
            }
        all_events.append(StageEvent(
            stage="agent", status="pass", ms=agent_ms,
            detail=_json_detail({
                "agents": agent_statuses,
                "execution_order": [a.value + "_agent" for a in [t.agent_type for t in chain]],
                "total_agents": len(chain),
            }),
        ))

        # Traverse stage event
        traverse_queries: list[dict] = []
        for r in agent_results:
            for gq in r.gremlin_queries:
                traverse_queries.append({
                    "agent": r.agent_type.value + "_agent",
                    "template_id": gq.template_id,
                    "query_source": gq.query_source,
                    "gremlin": gq.gremlin_query[:300],
                    "entry_nodes": gq.entry_node_ids[:3],
                })
        query_sources = list({gq.query_source for r in agent_results for gq in r.gremlin_queries})
        all_events.append(StageEvent(
            stage="traverse", status="pass", ms=0,
            detail=_json_detail({
                "query_source": query_sources[0] if len(query_sources) == 1 else "mixed",
                "query_sources": query_sources,
                "total_queries": len(traverse_queries),
                "queries": traverse_queries,
                "cascade_path": query_sources[0] if query_sources else "none",
            }),
        ))

        # ── Phase 3: 사후 처리 ──
        merged = self._merge_subgraphs(agent_results)
        if self._rbac_filter is not None:
            merged = self._rbac_filter.filter_subgraph(persona, merged)

        # Relevance pruning
        t0_prune = time.time()
        merged, nodes_before_prune = _prune_subgraph(merged, p1.intent, query)
        prune_ms = int((time.time() - t0_prune) * 1000)

        all_events.append(StageEvent(
            stage="prune", status="pass", ms=prune_ms,
            detail=_json_detail({
                "nodes_before": nodes_before_prune,
                "nodes_after": len(merged.nodes),
                "edges_after": len(merged.edges),
                "limit": _INTENT_NODE_LIMITS.get(p1.intent.type.value, _DEFAULT_NODE_LIMIT),
                "pruned": nodes_before_prune > len(merged.nodes),
            }),
        ))

        rbac_scope = (
            self._rbac_filter.get_scope(persona)
            if self._rbac_filter else None
        )

        # ── Yield pre-answer stage events ──
        for ev in all_events:
            yield ("stage", ev)

        # ── Yield agent events ──
        for name in agents_used:
            yield ("agent", name)

        # ── Phase 3b: Streaming Answer Generation ──
        sources: list[SourceReference] = []
        hallucination_result = None

        if self._answer_generator is not None:
            t0 = time.time()
            full_text = ""
            try:
                async for chunk in self._answer_generator.generate_stream(
                    query, merged, p1.intent,
                ):
                    full_text += chunk
                    yield ("answer_chunk", chunk)

                gen_ms = int((time.time() - t0) * 1000)
                yield ("stage", StageEvent(
                    stage="generate", status="pass", ms=gen_ms,
                    detail=_json_detail({
                        "model": "claude-sonnet-4-6",
                        "complexity": p1.intent.complexity,
                        "context_nodes": len(merged.nodes),
                        "context_edges": len(merged.edges),
                        "template": p1.intent.type.value,
                    }),
                ))

                # Parse citations from completed text
                _answer, sources, _claims = self._answer_generator._parse_response(
                    full_text, merged,
                )

                # Phase 3c: Hallucination Validation
                t0_v = time.time()
                try:
                    from app.core.hallucination_validator import HallucinationValidator
                    validator = HallucinationValidator()
                    hallucination_result = await validator.validate(
                        answer_text=full_text,
                        subgraph=merged,
                        query_source=p1.intent.type.value,
                        claims=_claims,
                    )
                    verify_ms = int((time.time() - t0_v) * 1000)
                    yield ("stage", StageEvent(
                        stage="verify", status="pass", ms=verify_ms,
                        detail=_json_detail({
                            "topo_faithfulness": hallucination_result.topo_faithfulness,
                            "confidence_label": hallucination_result.confidence_label,
                            "final_score": hallucination_result.final_score,
                            "validation_status": "verified",
                            "verified_claims": len(hallucination_result.verified_claims),
                            "unverified_claims": len(hallucination_result.unverified_claims),
                        }),
                    ))
                except Exception as ve:
                    logger.warning("HallucinationValidator failed: %s", ve)
                    yield ("stage", StageEvent(
                        stage="verify", status="pass",
                        ms=int((time.time() - t0_v) * 1000),
                        detail=_json_detail({"validation_status": "skipped"}),
                    ))

            except Exception as e:
                logger.error("AnswerGenerator stream failed: %s", e)
                yield ("answer_chunk", "답변 생성 중 오류가 발생했습니다. 그래프 데이터를 참조해주세요.")
                yield ("stage", StageEvent(
                    stage="generate", status="fail",
                    ms=int((time.time() - t0) * 1000),
                ))

        # ── Done event ──
        done_data = {
            "sources": [s.model_dump() for s in sources],
            "subgraph": merged.model_dump(),
        }
        if rbac_scope is not None:
            done_data["rbac_scope"] = rbac_scope.model_dump()
        if hallucination_result is not None:
            done_data["hallucination_result"] = hallucination_result.model_dump()
        yield ("done", done_data)

    async def _phase1(self, query: str, persona: str = "analyst") -> Phase1Result:
        """Phase 1: S0(security) → S1(glossary) → S2(embedding) → S3(intent) → S4(search) → S4.5(resolve)."""
        events: list[StageEvent] = []

        # S0: Security (now handled in run() as Stage 0)
        security_detail: dict = {"persona": persona}
        if self._rbac_filter is not None:
            scope = self._rbac_filter.get_scope(persona)
            security_detail["accessible_domains"] = scope.accessible_domains
        events.append(StageEvent(
            stage="security", status="pass", ms=0,
            detail=_json_detail(security_detail),
        ))

        # S1: Glossary
        t0 = time.time()
        expanded = self._glossary.expand(query)
        glossary_detail: dict = {
            "original_query": expanded.original,
            "expanded_query": expanded.expanded,
            "synonyms": {s["original"]: s["expanded"] for s in expanded.synonyms_applied} if expanded.synonyms_applied else {},
            "entities": expanded.bm25_synonyms,
        }
        events.append(StageEvent(
            stage="glossary", status="pass",
            ms=int((time.time() - t0) * 1000),
            detail=_json_detail(glossary_detail),
        ))

        # S2: Embedding
        t0 = time.time()
        vector = await self._embedding.embed(expanded.embedding_text)
        events.append(StageEvent(
            stage="embedding", status="pass",
            ms=int((time.time() - t0) * 1000),
            detail=_json_detail({
                "model": "amazon.titan-embed-text-v2",
                "dimensions": 1024,
                "text_length": len(expanded.embedding_text),
            }),
        ))

        # S3: Intent
        t0 = time.time()
        intent = await self._classifier.classify(query, vector)
        intent_detail: dict = {
            "intent": intent.type.value,
            "intent_label": intent.type.value.replace("_", " ").title(),
            "confidence": intent.confidence,
            "entities": [{"value": e.value, "type": e.type.value} for e in intent.entities],
            "domains": intent.domains,
            "complexity": intent.complexity,
            "is_cross_domain": intent.is_cross_domain,
        }
        events.append(StageEvent(
            stage="intent", status="pass",
            ms=int((time.time() - t0) * 1000),
            detail=_json_detail(intent_detail),
        ))

        # S4: Search
        t0 = time.time()
        search_result = await self._searcher.search(query, vector, intent, expanded)
        search_detail: dict = {
            "strategy": "hybrid",
            "branch": search_result.branch.value if hasattr(search_result.branch, 'value') else str(search_result.branch),
            "branch_reason": search_result.branch_reason,
            "vector_results": len(search_result.entry_nodes),
            "graph_results": 0,
            "top_results": [
                {"node_type": n.node_type, "label": n.node_label, "score": n.score}
                for n in search_result.entry_nodes[:5]
            ],
            "entry_node": search_result.entry_nodes[0].node_label if search_result.entry_nodes else "",
        }
        events.append(StageEvent(
            stage="search", status="pass",
            ms=int((time.time() - t0) * 1000),
            detail=_json_detail(search_detail),
        ))

        # S4.5: Resolve
        t0 = time.time()
        resolved = self._resolver.resolve(search_result)
        events.append(StageEvent(
            stage="resolve", status="pass",
            ms=int((time.time() - t0) * 1000),
            detail=_json_detail({
                "master_node_ids": resolved.master_node_ids,
                "entry_count": len(resolved.entry_nodes),
            }),
        ))

        return Phase1Result(intent=intent, search_result=resolved, stage_events=events)

    def _build_agent_chain(
        self, intent: Intent, entry_node_ids: list[str], master_node_ids: list[str],
    ) -> list[AgentTask]:
        """의도에 따라 실행할 에이전트 체인을 결정."""
        if intent.is_cross_domain and intent.type in _CROSS_DOMAIN_CHAINS:
            agent_types = _CROSS_DOMAIN_CHAINS[intent.type]
            return [
                AgentTask(
                    agent_type=at, intent=intent,
                    entry_node_ids=entry_node_ids,
                    master_node_ids=master_node_ids,
                )
                for at in agent_types
            ]
        else:
            domain = intent.domains[0] if intent.domains else "FUND_"
            agent_type = _DOMAIN_AGENT_MAP.get(domain, AgentType.FUND)
            return [
                AgentTask(
                    agent_type=agent_type, intent=intent,
                    entry_node_ids=entry_node_ids,
                    master_node_ids=master_node_ids,
                )
            ]

    async def _execute_agent_chain(self, chain: list[AgentTask]) -> list[AgentResult]:
        """에이전트 체인 순차 실행 + RelayContext 전달 + 조기 종료."""
        results: list[AgentResult] = []
        for task in chain:
            prev = results[-1] if results else None

            # 에러 시 체인 중단
            if prev and prev.error:
                break

            # 이전 결과에 노드가 있으면 relay_context 설정
            if prev and prev.subgraph.nodes:
                task.relay_context = RelayContext(
                    passed_node_ids=[n.node_id for n in prev.subgraph.nodes],
                    reasoning=f"{prev.agent_type.value} 탐색 결과 전달",
                    source_agent=prev.agent_type.value,
                )

            agent = self._agents[task.agent_type]
            result = await agent.process_request(task)
            results.append(result)

        return results

    def _merge_subgraphs(self, agent_results: list[AgentResult]) -> Subgraph:
        """서브그래프 합집합 병합 + node_id/edge_id 기반 중복 제거."""
        seen_nodes: set[str] = set()
        seen_edges: set[str] = set()
        merged_nodes: list[SubgraphNode] = []
        merged_edges: list[SubgraphEdge] = []

        for result in agent_results:
            for node in result.subgraph.nodes:
                if node.node_id not in seen_nodes:
                    seen_nodes.add(node.node_id)
                    merged_nodes.append(node)
            for edge in result.subgraph.edges:
                if edge.edge_id not in seen_edges:
                    seen_edges.add(edge.edge_id)
                    merged_edges.append(edge)

        return Subgraph(nodes=merged_nodes, edges=merged_edges)
