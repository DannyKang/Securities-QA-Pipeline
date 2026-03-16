"""10-Stage pipeline orchestrator with SSE event generation."""

from __future__ import annotations

import logging
import time
from typing import Any, AsyncGenerator

from app.agents.etf_agent import AgentResult
from app.agents.orchestrator import AgentOrchestrator
from app.clients.bedrock_client import BedrockClient
from app.clients.embedding_client import EmbeddingClient
from app.clients.neptune_client import NeptuneClient
from app.clients.opensearch_client import OpenSearchClient
from app.clients.rdb_client import RdbClient
from app.config import settings
from app.models.intent import Intent
from app.models.response import PipelineResult, SourceReference, StageEvent
from app.models.search import FusedResult
from app.models.validation import HallucinationResult
from app.pipeline.answer_generator import AnswerGenerator
from app.pipeline.context_refiner import ContextRefiner, RefinedContext
from app.pipeline.glossary_expander import GlossaryExpander
from app.pipeline.hallucination_validator import HallucinationValidator
from app.pipeline.intent_classifier import IntentClassifier
from app.pipeline.multi_searcher import MultiSearcher
from app.pipeline.result_fusioner import ResultFusioner
from app.pipeline.security_filter import BLOCKED_MESSAGE, SecurityFilter

logger = logging.getLogger(__name__)


class SSEEvent:
    """Lightweight SSE event wrapper."""

    def __init__(self, type: str, **kwargs: Any) -> None:
        self.type = type
        self.data = kwargs

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, **self.data}


class PipelineOrchestrator:
    def __init__(
        self,
        rdb: RdbClient,
        neptune: NeptuneClient,
        opensearch: OpenSearchClient,
        bedrock: BedrockClient,
        embedding: EmbeddingClient,
    ) -> None:
        self._security = SecurityFilter()
        self._glossary = GlossaryExpander()
        self._glossary.init()
        self._intent_clf = IntentClassifier(
            embedding_client=embedding,
            bedrock_client=bedrock,
            model_id=settings.intent_model_id,
        )
        self._intent_clf.initialize()
        self._searcher = MultiSearcher(rdb, opensearch, neptune, embedding)
        self._fusioner = ResultFusioner()
        self._agent_orch = AgentOrchestrator(rdb, neptune, opensearch, embedding, model_id=settings.agent_model_id)
        self._refiner = ContextRefiner()
        self._generator = AnswerGenerator(bedrock)
        self._validator = HallucinationValidator()
        self._embedding = embedding

    async def run(self, query: str, user_id: str = "") -> AsyncGenerator[SSEEvent, None]:
        events: list[StageEvent] = []

        # ── Stage 0: Security ────────────────────────────────────────
        t0 = time.monotonic()
        filt = self._security.check(query)
        ms = _ms(t0)
        evidence_security = {
            "input_query": query,
            "input_length": len(query),
            "checks": ["cypher_injection", "sql_injection", "prompt_injection", "length_check"],
            "result": "passed" if filt.passed else "blocked",
            "reason": filt.reason or "all checks passed",
        }
        if not filt.passed:
            events.append(StageEvent(stage="security", status="blocked", ms=ms, detail=filt.reason, evidence=evidence_security))
            yield SSEEvent("stage", stage="security", status="blocked", ms=ms, detail=filt.reason, evidence=evidence_security)
            yield SSEEvent("answer_chunk", text=BLOCKED_MESSAGE)
            yield SSEEvent("done", sources=[], subgraph={"nodes": [], "edges": []}, validation=None, data_sources_used=[])
            return
        events.append(StageEvent(stage="security", status="done", ms=ms, detail="passed", evidence=evidence_security))
        yield SSEEvent("stage", stage="security", status="done", ms=ms, detail="passed", evidence=evidence_security)

        # ── Stage 1: Glossary ────────────────────────────────────────
        t0 = time.monotonic()
        expanded = self._glossary.expand(query)
        ms = _ms(t0)
        evidence_glossary = {
            "original_query": expanded.original,
            "expanded_query": expanded.expanded,
            "synonyms_applied": expanded.synonyms_applied,
            "bm25_synonyms": expanded.bm25_synonyms[:10],
            "embedding_text": expanded.embedding_text[:200],
        }
        events.append(StageEvent(stage="glossary", status="done", ms=ms, detail=f"synonyms={len(expanded.synonyms_applied)}", evidence=evidence_glossary))
        yield SSEEvent("stage", stage="glossary", status="done", ms=ms, detail=f"synonyms={len(expanded.synonyms_applied)}", evidence=evidence_glossary)

        # ── Stage 2: Embedding ───────────────────────────────────────
        t0 = time.monotonic()
        query_vector = self._embedding.embed(expanded.embedding_text)
        ms = _ms(t0)
        evidence_embedding = {
            "input_text": expanded.embedding_text[:200],
            "model": "amazon.titan-embed-text-v2:0",
            "dimension": len(query_vector),
            "vector_sample": [round(v, 4) for v in query_vector[:5]] + ["..."],
        }
        events.append(StageEvent(stage="embedding", status="done", ms=ms, detail=f"dim={len(query_vector)}", evidence=evidence_embedding))
        yield SSEEvent("stage", stage="embedding", status="done", ms=ms, detail=f"dim={len(query_vector)}", evidence=evidence_embedding)

        # ── Stage 3: Intent + Routing ────────────────────────────────
        t0 = time.monotonic()
        intent = self._intent_clf.classify(query, expanded.expanded, query_vector)
        ms = _ms(t0)
        rd = intent.routing_decision
        detail = (
            f"route={rd.route.value}, family={rd.intent_family.value}, "
            f"conf={rd.confidence:.2f}, plan={intent.retrieval_plan.value}"
            if rd
            else f"intent={intent.type}, plan={intent.retrieval_plan.value}"
        )
        matched_kws = self._get_matched_keywords(intent.type, expanded.expanded)
        evidence_intent: dict[str, Any] = {
            "intent_type": intent.type,
            "confidence": intent.confidence,
            "retrieval_plan": intent.retrieval_plan.value,
            "complexity": intent.complexity,
            "entities": [
                {"name": e.name, "type": e.type, "confidence": e.confidence}
                for e in intent.entities
            ],
            "matched_keywords": matched_kws,
            "classification_method": self._intent_clf.classification_method,
        }
        if rd:
            evidence_intent.update({
                "intent_family": rd.intent_family.value,
                "route": rd.route.value,
                "needs": rd.needs.model_dump(),
                "fallback": rd.fallback.model_dump(),
                "routing_reason": rd.reason,
            })
        else:
            evidence_intent["routing_reason"] = self._get_routing_reason(
                intent.type, intent.retrieval_plan.value
            )
        events.append(StageEvent(stage="intent_routing", status="done", ms=ms, detail=detail, evidence=evidence_intent))
        yield SSEEvent("stage", stage="intent_routing", status="done", ms=ms, detail=detail, evidence=evidence_intent)

        # ── Stage 4: Multi-Search ────────────────────────────────────
        t0 = time.monotonic()
        search_result = self._searcher.search(intent, expanded, query_vector)

        # Empty-result fallback: if a single-source route returned nothing,
        # broaden to vector+keyword so downstream stages have context.
        _has_any = (
            search_result.rdb_records
            or search_result.vector_hits
            or search_result.keyword_hits
            or search_result.graph_hits
        )
        if not _has_any and rd is not None:
            fallback_queries = search_result.executed_queries
            route_val = rd.route.value
            if route_val == "sql_only":
                search_result.vector_hits = self._searcher._search_vector(query_vector, fallback_queries)
                search_result.keyword_hits = self._searcher._search_keyword(expanded, fallback_queries)
            elif route_val == "graph_only":
                search_result.vector_hits = self._searcher._search_vector(query_vector, fallback_queries)
                search_result.keyword_hits = self._searcher._search_keyword(expanded, fallback_queries)
            elif route_val == "vector_only":
                search_result.rdb_records = self._searcher._search_rdb(intent, fallback_queries)

        ms = _ms(t0)
        detail = (
            f"rdb={len(search_result.rdb_records)}, "
            f"kw={len(search_result.keyword_hits)}, "
            f"vec={len(search_result.vector_hits)}, "
            f"graph={len(search_result.graph_hits)}"
        )
        # Build Stage 4 executed queries summary for evidence
        stage4_queries = [
            {"type": q.query_type, "query": q.query_text, "source": q.source}
            for q in search_result.executed_queries
        ]
        evidence_search = {
            "retrieval_plan": intent.retrieval_plan.value,
            "rdb": {
                "count": len(search_result.rdb_records),
                "tables": list({r.source_table for r in search_result.rdb_records}),
                "sample": [
                    {k: str(v)[:80] for k, v in r.data.items() if k not in ("raw_data", "id", "created_at", "updated_at")}
                    for r in search_result.rdb_records[:3]
                ],
            },
            "keyword": {
                "count": len(search_result.keyword_hits),
                "top_scores": [
                    {"score": round(h.score, 3), "content": h.content[:80]}
                    for h in sorted(search_result.keyword_hits, key=lambda x: x.score, reverse=True)[:3]
                ],
            },
            "vector": {
                "count": len(search_result.vector_hits),
                "top_scores": [
                    {"score": round(h.score, 3), "content": h.content[:80]}
                    for h in sorted(search_result.vector_hits, key=lambda x: x.score, reverse=True)[:3]
                ],
            },
            "graph": {
                "count": len(search_result.graph_hits),
                "sample": [h.content[:100] for h in search_result.graph_hits[:3]],
            },
            "executed_queries": stage4_queries,
        }
        events.append(StageEvent(stage="multi_search", status="done", ms=ms, detail=detail, evidence=evidence_search))
        yield SSEEvent("stage", stage="multi_search", status="done", ms=ms, detail=detail, evidence=evidence_search)

        # ── Stage 5: Fusion ──────────────────────────────────────────
        t0 = time.monotonic()
        fused = self._fusioner.fuse(search_result)
        ms = _ms(t0)
        detail = f"strategy={fused.fusion_strategy}, items={len(fused.ranked_items)}, rdb={len(fused.rdb_records)}"
        evidence_fusion = {
            "strategy": fused.fusion_strategy,
            "total_before_dedup": fused.total_before_dedup,
            "after_dedup": len(fused.ranked_items),
            "rdb_records": len(fused.rdb_records),
            "top_ranked": [
                {"source": h.source, "score": round(h.score, 4), "content": h.content[:80]}
                for h in fused.ranked_items[:5]
            ],
        }
        events.append(StageEvent(stage="fusion", status="done", ms=ms, detail=detail, evidence=evidence_fusion))
        yield SSEEvent("stage", stage="fusion", status="done", ms=ms, detail=detail, evidence=evidence_fusion)

        # ── Stage 6: Agent ───────────────────────────────────────────
        t0 = time.monotonic()
        # Skip agent when routing is highly confident on a single-source route
        # AND Stage 4 already found data. If no data, let agent try to find it.
        _has_search_data = (
            search_result.rdb_records
            or search_result.vector_hits
            or search_result.keyword_hits
            or search_result.graph_hits
        )
        _skip_agent = (
            rd is not None
            and rd.confidence >= settings.confidence_high_threshold
            and rd.route.value in ("sql_only", "vector_only", "graph_only")
            and _has_search_data
        )
        agent_results = [] if _skip_agent else self._agent_orch.run(intent, fused)
        ms = _ms(t0)
        tools = []
        for ar in agent_results:
            tools.extend(ar.tools_used)
        detail = f"agents={len(agent_results)}, tools={tools}"
        evidence_agent = {
            "agent_count": len(agent_results),
            "agents": [],
        }
        for ar in agent_results:
            agent_info: dict[str, Any] = {
                "type": ar.agent_type,
                "tools_used": ar.tools_used,
                "tool_calls": ar.tool_calls,
                "rdb_records": len(ar.rdb_data),
                "graph_nodes": len(ar.subgraph.nodes),
                "graph_edges": len(ar.subgraph.edges),
                "executed_queries": ar.executed_queries[:6],
            }
            if ar.error:
                agent_info["error"] = ar.error
            evidence_agent["agents"].append(agent_info)
        events.append(StageEvent(stage="agent", status="done", ms=ms, detail=detail, evidence=evidence_agent))
        yield SSEEvent("stage", stage="agent", status="done", ms=ms, detail=detail, evidence=evidence_agent)
        for ar in agent_results:
            yield SSEEvent("agent", name=f"{ar.agent_type}_agent", tools_used=ar.tools_used)

        # ── Stage 7: Refine ──────────────────────────────────────────
        t0 = time.monotonic()
        refined = self._refiner.refine(agent_results, fused, intent)
        ms = _ms(t0)
        detail = f"nodes={refined.context_size.get('nodes',0)}, chunks={refined.context_size.get('chunks',0)}, rdb={refined.context_size.get('rdb_records',0)}"
        evidence_refine = {
            "context_size": refined.context_size,
            "rdb_tables": list({r.source_table for r in refined.rdb_data}),
            "rdb_sample_keys": [
                list(r.data.keys())[:5] for r in refined.rdb_data[:3]
            ],
            "top_nodes": [
                {
                    "labels": n.labels,
                    "value": str(n.properties.get("value") or n.properties.get("name") or n.node_id)[:60],
                }
                for n in refined.subgraph.nodes[:5]
            ],
            "top_edges": [
                {"type": e.edge_type}
                for e in refined.subgraph.edges[:5]
            ],
            "chunk_count": len(refined.text_chunks),
            "chunk_preview": [c[:80] for c in refined.text_chunks[:3]],
        }
        events.append(StageEvent(stage="refine", status="done", ms=ms, detail=detail, evidence=evidence_refine))
        yield SSEEvent("stage", stage="refine", status="done", ms=ms, detail=detail, evidence=evidence_refine)

        # ── Stage 8: Generate (streaming) ────────────────────────────
        t0 = time.monotonic()
        answer_parts: list[str] = []
        async for token in self._generator.generate(refined, intent, query):
            answer_parts.append(token)
            yield SSEEvent("answer_chunk", text=token)
        ms = _ms(t0)
        evidence_generate = {
            "model": "Claude (Bedrock)",
            "context_sent": {
                "rdb_records": len(refined.rdb_data),
                "graph_nodes": len(refined.subgraph.nodes),
                "graph_edges": len(refined.subgraph.edges),
                "text_chunks": len(refined.text_chunks),
            },
            "answer_length": sum(len(p) for p in answer_parts),
        }
        events.append(StageEvent(stage="generate", status="done", ms=ms, evidence=evidence_generate))
        yield SSEEvent("stage", stage="generate", status="done", ms=ms, evidence=evidence_generate)

        full_answer = "".join(answer_parts)

        # ── Stage 9: Verify ──────────────────────────────────────────
        t0 = time.monotonic()
        validation = self._validator.validate(full_answer, refined, agent_results)
        ms = _ms(t0)
        detail = f"score={validation.final_score}, label={validation.confidence_label}"
        evidence_verify = {
            "source_trust_score": validation.source_trust_score,
            "source_trust_reason": self._trust_reason(agent_results, refined),
            "claim_coverage": validation.claim_coverage,
            "numeric_accuracy": validation.numeric_accuracy,
            "final_score": validation.final_score,
            "confidence_label": validation.confidence_label,
            "formula": "final = source_trust * 0.3 + claim_coverage * 0.4 + numeric_accuracy * 0.3",
            "passed": validation.passed,
        }
        events.append(StageEvent(stage="verify", status="done", ms=ms, detail=detail, evidence=evidence_verify))
        yield SSEEvent("stage", stage="verify", status="done", ms=ms, detail=detail, evidence=evidence_verify)

        # ── Done ─────────────────────────────────────────────────────
        sources = self._build_sources(refined)
        data_sources = self._collect_data_sources(search_result, agent_results)
        subgraph_dict = refined.subgraph.model_dump() if refined.subgraph.nodes else {"nodes": [], "edges": []}
        executed_queries = self._collect_queries(search_result, agent_results)

        yield SSEEvent(
            "done",
            sources=[s.model_dump() for s in sources],
            subgraph=subgraph_dict,
            validation=validation.model_dump(),
            data_sources_used=data_sources,
            stage_events=[e.model_dump() for e in events],
            executed_queries=executed_queries,
        )

    # ------------------------------------------------------------------
    # Evidence helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_matched_keywords(intent_type: str, text: str) -> list[str]:
        """Return which keywords in the query triggered this intent."""
        from app.pipeline.intent_classifier import _INTENT_KEYWORDS
        keywords = _INTENT_KEYWORDS.get(intent_type, [])
        lower = text.lower()
        return [kw for kw in keywords if kw.lower() in lower]

    @staticmethod
    def _get_routing_reason(intent_type: str, plan: str) -> str:
        reasons = {
            "RDB_ONLY": "수수료/수익률/NAV/배당 등 정형 데이터 질문 → RDB만 조회",
            "RDB_FIRST": "개요/보유종목 질문 → RDB 우선, 필요시 텍스트 보충",
            "GRAPH": "투자전략/섹터 질문 → Knowledge Graph 중심 조회",
            "HYBRID": "비교/리스크/일반 질문 → 모든 소스 병렬 검색",
            "VECTOR": "유사 문서 검색 중심",
            "KEYWORD": "키워드 검색 중심",
        }
        return reasons.get(plan, f"{intent_type} → {plan}")

    @staticmethod
    def _trust_reason(agent_results: list[AgentResult], refined: RefinedContext) -> str:
        if refined.rdb_data:
            return "RDB 마스터데이터 포함 → 신뢰도 최고 (1.0)"
        tools: set[str] = set()
        for ar in agent_results:
            tools.update(ar.tools_used)
        if "query_rdb" in tools:
            return "RDB 도구 사용 → 신뢰도 최고 (1.0)"
        if "traverse_graph" in tools:
            return "Graph 도구 사용 → 신뢰도 높음 (0.9)"
        if "search_vectors" in tools or "search_keywords" in tools:
            return "텍스트 검색 도구 사용 → 신뢰도 보통 (0.7)"
        return "도구 미사용 → 기본 신뢰도 (0.5)"

    # ------------------------------------------------------------------

    @staticmethod
    def _build_sources(refined: RefinedContext) -> list[SourceReference]:
        sources: list[SourceReference] = []
        for rec in refined.rdb_data:
            sources.append(SourceReference(
                source_type="rdb",
                table_name=rec.source_table,
                text=str(rec.data)[:200],
            ))
        for node in refined.subgraph.nodes[:10]:
            text = (
                node.properties.get("value")
                or node.properties.get("name")
                or node.node_id
            )
            sources.append(SourceReference(
                source_type="graph",
                node_id=node.node_id,
                text=str(text)[:200],
            ))
        for chunk in refined.text_chunks[:5]:
            sources.append(SourceReference(
                source_type="vector",
                text=chunk[:200],
            ))
        return sources

    @staticmethod
    def _collect_queries(search_result, agent_results: list[AgentResult]) -> list[str]:
        queries: list[str] = []
        # Stage 4: Multi-Search queries (SQL, Vector kNN, BM25, Cypher)
        for eq in search_result.executed_queries:
            if eq.query_type == "sql":
                params_str = ", ".join(f"{k}='{v}'" for k, v in eq.params.items())
                queries.append(f"[SQL] {eq.query_text}  -- params: {params_str}")
            elif eq.query_type == "vector_knn":
                queries.append(f"[Vector kNN] {eq.query_text}")
            elif eq.query_type == "bm25_keyword":
                queries.append(f"[BM25] index='{eq.source}', query='{eq.query_text[:120]}'")
            elif eq.query_type == "cypher":
                queries.append(f"[Cypher] {eq.query_text}")
        # Stage 6: Agent queries (Cypher, SQL, Vector, etc.)
        for ar in agent_results:
            queries.extend(ar.executed_queries)
        return queries

    @staticmethod
    def _collect_data_sources(search_result, agent_results) -> list[str]:
        used: set[str] = set()
        if search_result.rdb_records:
            used.add("rdb")
        if search_result.keyword_hits:
            used.add("keyword")
        if search_result.vector_hits:
            used.add("vector")
        if search_result.graph_hits:
            used.add("graph")
        for ar in agent_results:
            for t in ar.tools_used:
                if "rdb" in t:
                    used.add("rdb")
                elif "graph" in t:
                    used.add("graph")
                elif "vector" in t:
                    used.add("vector")
                elif "keyword" in t:
                    used.add("keyword")
        return sorted(used)


def _ms(t0: float) -> int:
    return int((time.monotonic() - t0) * 1000)
