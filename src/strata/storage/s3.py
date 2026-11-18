from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from urllib.parse import ParseResult

from strata.errors import StorageError
from strata.storage.base import Storage, validate_key


class S3Storage(Storage):
    """An S3 bucket, optionally under a prefix. `boto3` is imported lazily so
    producers that never touch S3 do not pay for it at cold start."""

    scheme = "s3"

    def __init__(self, bucket: str, prefix: str = "", client: Any | None = None) -> None:
        if not bucket:
            raise StorageError("an S3 storage needs a bucket")
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self._client = client

    @classmethod
    def from_uri(cls, uri: ParseResult) -> S3Storage:
        return cls(bucket=uri.netloc, prefix=uri.path)

    @property
    def client(self) -> Any:
        if self._client is None:
            import boto3

            self._client = boto3.client("s3")
        return self._client

    @property
    def uri(self) -> str:
        return f"s3://{self.bucket}/{self.prefix}" if self.prefix else f"s3://{self.bucket}"

    def _full(self, key: str) -> str:
        key = validate_key(key)
        return f"{self.prefix}/{key}" if self.prefix else key

    def _relative(self, full: str) -> str:
        return full[len(self.prefix) + 1 :] if self.prefix else full

    def put(self, key: str, data: bytes) -> str:
        self.client.put_object(Bucket=self.bucket, Key=self._full(key), Body=data)
        return self.object_uri(key)

    def get(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=self._full(key))
        except self.client.exceptions.NoSuchKey as error:
            raise StorageError(f"no object at {self.object_uri(key)}") from error
        body: bytes = response["Body"].read()
        return body

    def exists(self, key: str) -> bool:
        response = self.client.list_objects_v2(
            Bucket=self.bucket, Prefix=self._full(key), MaxKeys=1
        )
        return any(item["Key"] == self._full(key) for item in response.get("Contents", []))

    def list(self, prefix: str = "") -> Iterator[str]:
        full_prefix = f"{self.prefix}/{prefix}" if self.prefix else prefix
        paginator = self.client.get_paginator("list_objects_v2")
        keys: list[str] = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=full_prefix):
            keys.extend(self._relative(item["Key"]) for item in page.get("Contents", []))
        return iter(sorted(keys))
