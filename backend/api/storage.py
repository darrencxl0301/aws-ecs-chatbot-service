"""File storage: local directory for development, S3 in the cloud."""

from pathlib import Path
from typing import Any, Protocol

from backend.api.config import Settings


class Storage(Protocol):
    def save(self, name: str, data: bytes, content_type: str | None) -> str:
        """Store the bytes and return the storage key."""
        ...


class LocalStorage:
    def __init__(self, directory: str) -> None:
        self._dir = Path(directory)

    def save(self, name: str, data: bytes, content_type: str | None) -> str:
        self._dir.mkdir(parents=True, exist_ok=True)
        (self._dir / name).write_bytes(data)
        return name


class S3Storage:
    def __init__(self, bucket: str, prefix: str, client: Any = None) -> None:
        if client is None:
            import boto3  # imported lazily so local runs and tests never need AWS

            client = boto3.client("s3")  # credentials come from the ECS task role
        self._client = client
        self._bucket = bucket
        self._prefix = prefix

    def save(self, name: str, data: bytes, content_type: str | None) -> str:
        key = f"{self._prefix}{name}"
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return key


def build_storage(settings: Settings) -> Storage:
    if settings.storage_backend == "local":
        return LocalStorage(settings.local_storage_dir)
    if settings.storage_backend == "s3":
        if not settings.s3_bucket:
            raise ValueError("STORAGE_BACKEND=s3 requires S3_BUCKET")
        return S3Storage(settings.s3_bucket, settings.s3_prefix)
    raise ValueError(f"Unknown STORAGE_BACKEND: {settings.storage_backend!r}")
