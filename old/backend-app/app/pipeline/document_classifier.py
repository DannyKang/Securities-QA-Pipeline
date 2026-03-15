"""Phase 0: Document Classification — PDF -> DocumentType via Bedrock Opus Multimodal."""

import json
import logging

from app.clients.bedrock_client import BedrockClient
from app.clients.s3_client import S3Client
from app.config import settings
from app.models.document import ClassificationResult, DocumentType
from app.pipeline.prompts.classification_prompt import (
    CLASSIFICATION_SYSTEM_PROMPT,
    CLASSIFICATION_USER_PROMPT,
)

logger = logging.getLogger("pipeline.classifier")


class DocumentClassifier:

    def __init__(self, bedrock: BedrockClient, s3: S3Client):
        self._bedrock = bedrock
        self._s3 = s3

    async def classify(self, bucket: str, s3_key: str) -> ClassificationResult:
        """Classify a PDF document by sending it to Bedrock Opus as multimodal input."""
        logger.info("Phase 0: Classifying %s/%s", bucket, s3_key)

        pdf_bytes = await self._s3.read_bytes(bucket, s3_key)
        if pdf_bytes is None:
            raise FileNotFoundError(f"PDF not found: s3://{bucket}/{s3_key}")

        import base64
        pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")

        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 4096,
            "system": CLASSIFICATION_SYSTEM_PROMPT,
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
                        {"type": "text", "text": CLASSIFICATION_USER_PROMPT},
                    ],
                }
            ],
        }

        response = await self._bedrock.invoke_with_retry(
            settings.bedrock_opus_model_id, body
        )

        text = response["content"][0]["text"]
        # Extract JSON from response (handle possible markdown code blocks)
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            text = text.rsplit("```", 1)[0]
        data = json.loads(text)

        # Normalize key_evidence to list
        evidence = data.get("key_evidence", [])
        if isinstance(evidence, str):
            evidence = [evidence]

        result = ClassificationResult(
            document_type=DocumentType(data["document_type"]),
            document_title=data["document_title"],
            page_count=data.get("page_count", 0),
            confidence=data["confidence"],
            key_evidence=evidence,
        )

        logger.info(
            "Phase 0 result: type=%s, confidence=%.2f, title=%s",
            result.document_type.value, result.confidence, result.document_title,
        )
        return result
