"""Bedrock LLM client – invoke and streaming with exponential backoff."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, AsyncGenerator

import boto3
from botocore.exceptions import ClientError

from app.config import settings

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
BASE_DELAY = 1.0


class BedrockClient:
    def __init__(self) -> None:
        self._client: Any = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @property
    def available(self) -> bool:
        return self._client is not None

    def init(self) -> None:
        try:
            session = boto3.Session(region_name=settings.aws_region)
            self._client = session.client("bedrock-runtime")
            logger.info("BedrockClient initialised (region=%s)", settings.aws_region)
        except Exception:
            logger.exception("BedrockClient init failed – LLM disabled")

    def close(self) -> None:
        self._client = None
        logger.info("BedrockClient closed")

    # ------------------------------------------------------------------
    # Invoke (non-streaming)
    # ------------------------------------------------------------------

    def invoke(
        self,
        messages: list[dict[str, str]],
        system: str = "",
        model_id: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        if self._client is None:
            logger.warning("BedrockClient disabled – returning empty response")
            return {"content": [{"type": "text", "text": ""}], "stop_reason": "end_turn"}

        model_id = model_id or settings.response_llm
        body = self._build_body(messages, system, max_tokens, temperature)

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = self._client.invoke_model(modelId=model_id, body=json.dumps(body))
                result = json.loads(resp["body"].read())
                return result
            except ClientError as e:
                if e.response["Error"]["Code"] == "ThrottlingException" and attempt < MAX_RETRIES:
                    delay = BASE_DELAY * (2 ** (attempt - 1))
                    logger.warning("Bedrock throttled, retry %d/%d in %.1fs", attempt, MAX_RETRIES, delay)
                    time.sleep(delay)
                else:
                    raise

        raise RuntimeError("Bedrock invoke failed after retries")

    # ------------------------------------------------------------------
    # Invoke (streaming)
    # ------------------------------------------------------------------

    async def invoke_stream(
        self,
        messages: list[dict[str, str]],
        system: str = "",
        model_id: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> AsyncGenerator[str, None]:
        if self._client is None:
            logger.warning("BedrockClient disabled – returning empty stream")
            yield "서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요."
            return

        model_id = model_id or settings.response_llm
        body = self._build_body(messages, system, max_tokens, temperature)

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = self._client.invoke_model_with_response_stream(
                    modelId=model_id, body=json.dumps(body)
                )
                stream = resp.get("body")
                if stream is None:
                    return

                for event in stream:
                    chunk = event.get("chunk")
                    if chunk:
                        payload = json.loads(chunk["bytes"])
                        if payload.get("type") == "content_block_delta":
                            delta = payload.get("delta", {})
                            text = delta.get("text", "")
                            if text:
                                yield text
                return
            except ClientError as e:
                if e.response["Error"]["Code"] == "ThrottlingException" and attempt < MAX_RETRIES:
                    delay = BASE_DELAY * (2 ** (attempt - 1))
                    logger.warning("Bedrock stream throttled, retry %d/%d in %.1fs", attempt, MAX_RETRIES, delay)
                    time.sleep(delay)
                else:
                    raise

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_body(
        messages: list[dict[str, str]],
        system: str,
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages,
        }
        if system:
            body["system"] = system
        return body
