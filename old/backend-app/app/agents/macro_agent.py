"""MacroAgent for Unit 3+4: Multi-Agent Orchestration + Fallback Cascade."""

import logging
import time

from app.agents.base_agent import BaseAgent
from app.models.agent import AgentResult, AgentTask, AgentType, GremlinQueryInfo
from app.models.template import TemplateExecution
from app.models.traversal import Subgraph, SubgraphEdge, SubgraphNode, TraversalEvent

logger = logging.getLogger("graphrag.agent.macro")


class MacroAgent(BaseAgent):
    namespace = "MACRO_"
    agent_type = AgentType.MACRO

    def __init__(self, neptune, router=None, engine=None):
        self._neptune = neptune
        self._router = router
        self._engine = engine

    async def process_request(self, task: AgentTask) -> AgentResult:
        try:
            if self._router and self._engine:
                return await self._process_with_cascade(task)
            return await self._process_legacy(task)
        except Exception as e:
            logger.error("MacroAgent error: %s", e)
            return AgentResult(
                agent_type=self.agent_type,
                subgraph=Subgraph(),
                error=str(e),
            )

    async def _process_with_cascade(self, task: AgentTask) -> AgentResult:
        """Unit 4: Template → Comprehensive → Neighborhood."""

        def _extract_queries(chain_result, source: str) -> list[GremlinQueryInfo]:
            return [
                GremlinQueryInfo(
                    template_id=ex.template_id,
                    gremlin_query=ex.gremlin_query,
                    query_source=source,
                    entry_node_ids=ex.entry_node_ids,
                )
                for ex in chain_result.executions
            ]

        # Step 1: Template routing
        chain = self._router.route(task.intent, task.master_node_ids)
        if chain:
            result = await self._engine.traverse(chain.executions)
            if result.nodes:
                return AgentResult(
                    agent_type=self.agent_type,
                    subgraph=Subgraph(nodes=result.nodes, edges=result.edges),
                    traversal_events=result.events,
                    query_source="template",
                    gremlin_queries=_extract_queries(chain, "template"),
                )

        # Step 2: Comprehensive fallback
        fallback = self._router.build_comprehensive_fallback(
            self.namespace, task.master_node_ids,
        )
        if fallback:
            result = await self._engine.traverse(fallback.executions)
            if result.nodes:
                return AgentResult(
                    agent_type=self.agent_type,
                    subgraph=Subgraph(nodes=result.nodes, edges=result.edges),
                    traversal_events=result.events,
                    query_source="comprehensive_fallback",
                    gremlin_queries=_extract_queries(fallback, "comprehensive_fallback"),
                )

        # Step 3: Neighborhood fallback
        nb = self._router.build_neighborhood_fallback(task.master_node_ids)
        if nb:
            result = await self._engine.traverse(nb.executions)
            if result.nodes:
                return AgentResult(
                    agent_type=self.agent_type,
                    subgraph=Subgraph(nodes=result.nodes, edges=result.edges),
                    traversal_events=result.events,
                    query_source="neighborhood_fallback",
                    gremlin_queries=_extract_queries(nb, "neighborhood_fallback"),
                )

        # Step 4: Legacy namespace query as final safety net
        return await self._process_legacy(task)

    async def _process_legacy(self, task: AgentTask) -> AgentResult:
        """Unit 3 legacy: direct Neptune query."""
        nodes: list[SubgraphNode] = []
        events: list[TraversalEvent] = []

        for master_id in task.master_node_ids:
            ts = time.time()
            query = self._build_namespace_query(master_id)
            raw = await self._neptune.execute(query)
            dur = int((time.time() - ts) * 1000)
            events.append(TraversalEvent(
                timestamp=ts, agent_type=self.agent_type.value,
                event_type="query_end", duration_ms=dur,
            ))
            for item in raw:
                nid = item.get("T.id", "")
                ntype = item.get("T.label", "")
                props = {k: v for k, v in item.items() if not k.startswith("T.")}
                nodes.append(SubgraphNode(node_id=nid, node_type=ntype, properties=props))

        relay_out = task.relay_context
        if task.relay_context and task.relay_context.passed_node_ids:
            for nid in task.relay_context.passed_node_ids:
                ts = time.time()
                query = self._build_namespace_query(nid)
                raw = await self._neptune.execute(query)
                dur = int((time.time() - ts) * 1000)
                events.append(TraversalEvent(
                    timestamp=ts, agent_type=self.agent_type.value,
                    event_type="query_end", detail=f"relay from {task.relay_context.source_agent}",
                    duration_ms=dur,
                ))
                for item in raw:
                    nid_ = item.get("T.id", "")
                    ntype = item.get("T.label", "")
                    props = {k: v for k, v in item.items() if not k.startswith("T.")}
                    nodes.append(SubgraphNode(node_id=nid_, node_type=ntype, properties=props))

        seen_ids: set[str] = set()
        unique_nodes: list[SubgraphNode] = []
        for n in nodes:
            if n.node_id not in seen_ids:
                seen_ids.add(n.node_id)
                unique_nodes.append(n)
        edges: list[SubgraphEdge] = await self._query_edges(
            self._neptune, list(seen_ids),
        )

        gremlin_queries = [
            GremlinQueryInfo(
                template_id="namespace_query",
                gremlin_query=self._build_namespace_query(mid),
                query_source="namespace",
                entry_node_ids=[mid],
            )
            for mid in task.master_node_ids
        ]

        return AgentResult(
            agent_type=self.agent_type,
            subgraph=Subgraph(nodes=unique_nodes, edges=edges),
            traversal_events=events,
            relay_context=relay_out,
            gremlin_queries=gremlin_queries,
        )
