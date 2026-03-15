"""Neptune OpenCypher client – supports both Neptune Database and Analytics."""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3

from app.config import settings

logger = logging.getLogger(__name__)


def _parse_uri(uri: str) -> tuple[str, str]:
    """Return (kind, identifier) from a Neptune URI.

    - ``neptune-graph://<graph-id>``  →  ("analytics", "<graph-id>")
    - ``neptune-db://<endpoint>``     →  ("database", "<endpoint>")
    """
    if uri.startswith("neptune-graph://"):
        return "analytics", uri.removeprefix("neptune-graph://")
    if uri.startswith("neptune-db://"):
        return "database", uri.removeprefix("neptune-db://")
    raise ValueError(f"Unsupported graph_store URI: {uri}")


def _extract_region(endpoint: str) -> str:
    """Best-effort region extraction from a Neptune endpoint hostname."""
    parts = endpoint.split(".")
    for i, p in enumerate(parts):
        if p in ("neptune", "neptune-graph"):
            return parts[i - 1]
    return settings.aws_region


def _inline_params(query: str, params: dict[str, Any]) -> str:
    """Replace $param placeholders with literal values for Neptune Database."""
    for key, val in params.items():
        placeholder = f"${key}"
        if isinstance(val, str):
            escaped = val.replace("\\", "\\\\").replace("'", "\\'")
            literal = f"'{escaped}'"
        elif isinstance(val, bool):
            literal = "true" if val else "false"
        elif isinstance(val, (int, float)):
            literal = str(val)
        else:
            escaped = str(val).replace("\\", "\\\\").replace("'", "\\'")
            literal = f"'{escaped}'"
        query = query.replace(placeholder, literal)
    return query


class NeptuneClient:
    def __init__(self) -> None:
        self._kind: str = ""
        self._identifier: str = ""
        self._client: Any = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def init(self) -> None:
        uri = settings.graph_store_read or settings.graph_store
        if not uri:
            logger.warning("graph_store not configured – NeptuneClient disabled")
            return

        try:
            self._kind, self._identifier = _parse_uri(uri)
            region = _extract_region(self._identifier) if self._kind == "database" else settings.aws_region
            session = boto3.Session(region_name=region)

            if self._kind == "analytics":
                self._client = session.client("neptune-graph")
                logger.info("NeptuneClient (analytics) graph_id=%s", self._identifier)
            else:
                self._client = session.client(
                    "neptunedata",
                    endpoint_url=f"https://{self._identifier}:8182",
                )
                logger.info("NeptuneClient (database) endpoint=%s", self._identifier[:40])
        except Exception:
            logger.exception("NeptuneClient init failed – Graph disabled")

    def close(self) -> None:
        self._client = None
        logger.info("NeptuneClient closed")

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def execute(self, query: str, params: dict[str, Any] | None = None) -> list[dict]:
        if self._client is None:
            logger.warning("NeptuneClient disabled – returning empty results")
            return []

        params = params or {}

        if self._kind == "analytics":
            resp = self._client.execute_query(
                graphIdentifier=self._identifier,
                queryString=query,
                parameters=params,
                language="OPEN_CYPHER",
                planCache="DISABLED",
            )
            payload = json.loads(resp["payload"].read())
            return payload.get("results", [])
        else:
            # Neptune Database openCypher doesn't support $param bindings;
            # substitute parameters inline.
            resolved = _inline_params(query, params)
            resp = self._client.execute_open_cypher_query(openCypherQuery=resolved)
            return resp.get("results", [])

    def execute_batch(
        self, queries: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict]]:
        return [self.execute(q, p) for q, p in queries]

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def get_stats(self) -> dict[str, dict]:
        node_rows = self.execute(
            "MATCH (n) RETURN labels(n) AS labels, count(n) AS cnt"
        )
        nodes = {str(r["labels"]): r["cnt"] for r in node_rows}

        edge_rows = self.execute(
            "MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS cnt"
        )
        edges = {r["type"]: r["cnt"] for r in edge_rows}

        return {"nodes": nodes, "edges": edges}

    def ping(self) -> bool:
        try:
            self.execute("RETURN 1 AS ok")
            return True
        except Exception:
            logger.exception("Neptune ping failed")
            return False
