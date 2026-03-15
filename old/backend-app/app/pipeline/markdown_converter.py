"""Phase 1: PDF -> Markdown Conversion via Bedrock Opus Multimodal with document-type-specific prompts.

Uses streaming API (invoke_model_with_response_stream) to avoid read timeout on large PDFs.
"""

import base64
import json
import logging

from fastapi.concurrency import run_in_threadpool

from app.clients.bedrock_client import BedrockClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import DocumentType
from app.pipeline.prompts.prompt_a_prospectus import PROSPECTUS_SYSTEM_PROMPT
from app.pipeline.prompts.prompt_b_credit import CREDIT_SYSTEM_PROMPT
from app.pipeline.prompts.prompt_c_macro import MACRO_SYSTEM_PROMPT
from app.pipeline.prompts.prompt_d_marketing import MARKETING_SYSTEM_PROMPT

logger = logging.getLogger("pipeline.converter")

PROMPT_MAP: dict[DocumentType, str] = {
    DocumentType.FUND_PROSPECTUS: PROSPECTUS_SYSTEM_PROMPT,
    DocumentType.CREDIT_REPORT: CREDIT_SYSTEM_PROMPT,
    DocumentType.MACRO_WEEKLY: MACRO_SYSTEM_PROMPT,
    DocumentType.FUND_MARKETING: MARKETING_SYSTEM_PROMPT,
}


class MarkdownConverter:

    def __init__(self, bedrock: BedrockClient, s3: S3Client):
        self._bedrock = bedrock
        self._s3 = s3

    async def convert(
        self, bucket: str, s3_key: str, document_type: DocumentType
    ) -> str:
        """Convert a PDF to Markdown using streaming API to avoid timeout on large docs."""
        logger.info("Phase 1: Converting %s (type=%s)", s3_key, document_type.value)

        pdf_bytes = await self._s3.read_bytes(bucket, s3_key)
        if pdf_bytes is None:
            raise FileNotFoundError(f"PDF not found: s3://{bucket}/{s3_key}")

        pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")
        system_prompt = PROMPT_MAP[document_type]

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 100000,
            "system": system_prompt,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": pdf_b64,
                            },
                        },
                        {
                            "type": "text",
                            "text": "이 PDF를 시스템 프롬프트의 규칙에 따라 Markdown으로 변환하세요.",
                        },
                    ],
                }
            ],
        }

        # Use streaming API to avoid read timeout on large documents
        stream_response = await self._bedrock.invoke_stream_with_retry(
            settings.bedrock_opus_model_id, body
        )

        # Collect streamed chunks into full text
        markdown = await run_in_threadpool(self._collect_stream, stream_response)
        logger.info("Phase 1 complete: %d chars generated", len(markdown))
        return markdown

    def _collect_stream(self, stream_response) -> str:
        """Collect streaming response chunks into a single string."""
        chunks = []
        event_stream = stream_response["body"]
        for event in event_stream:
            chunk = event.get("chunk")
            if chunk:
                payload = json.loads(chunk["bytes"])
                if payload.get("type") == "content_block_delta":
                    delta = payload.get("delta", {})
                    text = delta.get("text", "")
                    if text:
                        chunks.append(text)
        return "".join(chunks)
