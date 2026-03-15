"""S3 client for JSON and binary read/write."""

import json
import logging

from botocore.exceptions import ClientError
from fastapi.concurrency import run_in_threadpool

logger = logging.getLogger("graphrag.s3")


class S3Client:

    def __init__(self, client):
        self._client = client

    async def read_json(self, bucket: str, key: str) -> dict | None:
        try:
            result = await run_in_threadpool(
                self._client.get_object, Bucket=bucket, Key=key
            )
            body = result["Body"].read()
            return json.loads(body)
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                logger.warning("S3 key not found: s3://%s/%s", bucket, key)
                return None
            raise

    async def write_json(self, bucket: str, key: str, data) -> None:
        await run_in_threadpool(
            self._client.put_object,
            Bucket=bucket,
            Key=key,
            Body=json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
            ContentType="application/json",
        )

    async def read_bytes(self, bucket: str, key: str) -> bytes | None:
        try:
            result = await run_in_threadpool(
                self._client.get_object, Bucket=bucket, Key=key
            )
            return result["Body"].read()
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                logger.warning("S3 key not found: s3://%s/%s", bucket, key)
                return None
            raise

    async def write_bytes(self, bucket: str, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        await run_in_threadpool(
            self._client.put_object,
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    async def write_text(self, bucket: str, key: str, text: str) -> None:
        await run_in_threadpool(
            self._client.put_object,
            Bucket=bucket,
            Key=key,
            Body=text.encode("utf-8"),
            ContentType="text/markdown; charset=utf-8",
        )

    async def read_text(self, bucket: str, key: str) -> str | None:
        data = await self.read_bytes(bucket, key)
        if data is None:
            return None
        return data.decode("utf-8")
