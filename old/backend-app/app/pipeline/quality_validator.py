"""Phase 1.5: Markdown Quality Validation via Bedrock Opus.

Uses streaming API (invoke_model_with_response_stream) to avoid read timeout on large PDFs.
"""

import base64
import json
import logging

from fastapi.concurrency import run_in_threadpool

from app.clients.bedrock_client import BedrockClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import QualityLevel, QualityReport
from app.pipeline.prompts.quality_prompt import (
    QUALITY_SYSTEM_PROMPT,
    QUALITY_USER_PROMPT,
)

logger = logging.getLogger("pipeline.quality")


class QualityValidator:

    def __init__(self, bedrock: BedrockClient, s3: S3Client):
        self._bedrock = bedrock
        self._s3 = s3

    async def validate(
        self, bucket: str, s3_key: str, markdown: str
    ) -> QualityReport:
        """Validate Markdown quality by comparing with original PDF."""
        logger.info("Phase 1.5: Validating quality for %s", s3_key)

        pdf_bytes = await self._s3.read_bytes(bucket, s3_key)
        if pdf_bytes is None:
            raise FileNotFoundError(f"PDF not found: s3://{bucket}/{s3_key}")

        pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 8192,
            "system": QUALITY_SYSTEM_PROMPT,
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
                            "text": f"## 변환된 Markdown\n\n{markdown}\n\n---\n\n{QUALITY_USER_PROMPT}",
                        },
                    ],
                }
            ],
        }

        # Use streaming API to avoid read timeout on large documents
        stream_response = await self._bedrock.invoke_stream_with_retry(
            settings.bedrock_opus_model_id, body
        )

        text = await run_in_threadpool(self._collect_stream, stream_response)

        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]
        data = json.loads(text)

        # Map overall_quality to QualityLevel
        quality = QualityLevel(data.get("overall_quality", "high"))

        # Calculate percentages from structured data
        page_cov = data.get("page_coverage", {})
        total_pages = page_cov.get("total_pdf_pages", 1)
        md_markers = page_cov.get("md_page_markers", total_pages)
        page_pct = (md_markers / max(total_pages, 1)) * 100

        table_comp = data.get("table_completeness", {})
        pdf_tables = table_comp.get("pdf_tables", 1)
        md_tables = table_comp.get("md_tables", pdf_tables)
        table_pct = (md_tables / max(pdf_tables, 1)) * 100

        numeric = data.get("numeric_samples", [])
        found_count = sum(1 for s in numeric if s.get("found_in_md", False))
        numeric_pct = (found_count / max(len(numeric), 1)) * 100

        issues = data.get("information_gaps", [])
        missing_tables = table_comp.get("missing_tables", [])
        if missing_tables:
            issues.extend(f"Missing table: {t}" for t in missing_tables)

        retry_sections = []
        recommendation = data.get("recommendation", "")
        if "재처리" in recommendation:
            retry_sections = [recommendation]

        report = QualityReport(
            quality=quality,
            page_coverage_pct=round(page_pct, 1),
            table_completeness_pct=round(table_pct, 1),
            numerical_accuracy_pct=round(numeric_pct, 1),
            issues=issues,
            retry_sections=retry_sections,
        )

        logger.info(
            "Phase 1.5 result: quality=%s, pages=%.1f%%, tables=%.1f%%, numeric=%.1f%%",
            report.quality.value, report.page_coverage_pct,
            report.table_completeness_pct, report.numerical_accuracy_pct,
        )
        return report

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
