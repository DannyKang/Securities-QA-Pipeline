"""Agent orchestrator – routes intent to the correct Strands domain agent."""

from __future__ import annotations

import logging

from app.agents.etf_agent import AgentResult, EtfAgent
from app.models.intent import Intent
from app.models.search import FusedResult

logger = logging.getLogger(__name__)


class AgentOrchestrator:
    def __init__(self, rdb, neptune, opensearch, embedding, model_id: str) -> None:
        self._etf_agent = EtfAgent(rdb, neptune, opensearch, embedding, model_id)

    def run(self, intent: Intent, fused: FusedResult) -> list[AgentResult]:
        domain = intent.domains[0] if intent.domains else "etf"
        results: list[AgentResult] = []

        if domain == "etf":
            result = self._etf_agent.process(intent, fused)
            results.append(result)
        else:
            # Fallback to ETF agent for now (fund/bond agents to be added)
            logger.warning("Unknown domain %s, falling back to etf_agent", domain)
            result = self._etf_agent.process(intent, fused)
            result.agent_type = domain
            results.append(result)

        return results
