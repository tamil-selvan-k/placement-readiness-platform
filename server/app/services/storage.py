"""Storage backend: AWS S3 only. No local-disk fallback."""

from __future__ import annotations

import os
import uuid
from typing import Any, Protocol, runtime_checkable

from app.config import get_settings


@runtime_checkable
class StorageBackend(Protocol):
    """Protocol satisfied by S3StorageBackend."""

    async def presign_put(
        self, object_key: str, mime_type: str, expires_in: int
    ) -> str: ...

    async def presign_get(self, object_key: str, expires_in: int) -> str: ...

    async def upload(self, object_key: str, data: bytes, mime_type: str) -> None: ...

    async def delete(self, object_key: str) -> None: ...

    async def exists(self, object_key: str) -> bool: ...

    async def head(self, object_key: str) -> dict[str, int | bool]: ...

    async def download(self, object_key: str) -> bytes: ...

    @property
    def bucket(self) -> str: ...

    @property
    def provider_name(self) -> str: ...


class S3StorageBackend:
    """Production backend using AWS S3 presigned URLs."""

    def __init__(
        self,
        bucket: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        self._bucket = bucket
        self._region = region
        # Store as None when empty so boto3 falls back to the credential chain.
        self._access_key_id = access_key_id or None
        self._secret_access_key = secret_access_key or None
        # Main-thread client used ONLY for local-computation presign calls
        # (generate_presigned_url makes no network I/O).  Network-bound ops
        # (upload/delete/head/download) create a fresh client inside asyncio.to_thread
        # to avoid credential-refresh races on shared botocore internal state.
        import boto3
        self._client = boto3.client(
            "s3",
            region_name=self._region,
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
        )

    @property
    def bucket(self) -> str:
        return self._bucket

    @property
    def provider_name(self) -> str:
        return "s3"

    async def presign_put(
        self, object_key: str, mime_type: str, expires_in: int
    ) -> str:
        # generate_presigned_url is a local computation — no network I/O, safe to call directly.
        url: str = self._client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self._bucket, "Key": object_key, "ContentType": mime_type},
            ExpiresIn=expires_in,
        )
        return url

    async def presign_get(self, object_key: str, expires_in: int) -> str:
        # generate_presigned_url is a local computation — no network I/O, safe to call directly.
        url: str = self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self._bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )
        return url

    def _new_client(self) -> Any:
        """Return a fresh boto3 S3 client for use inside asyncio.to_thread.

        boto3 clients are not safe to share across threads when STS credentials
        are in use (concurrent threads can race inside botocore's credential-
        refresh path).  Creating a new client per threaded call is cheap
        (no network I/O) and avoids the race entirely.
        """
        import boto3
        return boto3.client(
            "s3",
            region_name=self._region,
            aws_access_key_id=self._access_key_id,
            aws_secret_access_key=self._secret_access_key,
        )

    async def upload(self, object_key: str, data: bytes, mime_type: str) -> None:
        """Upload raw bytes directly to S3 (server-side upload path)."""
        import asyncio

        client = self._new_client()

        def _put() -> None:
            client.put_object(
                Bucket=self._bucket,
                Key=object_key,
                Body=data,
                ContentType=mime_type,
            )

        await asyncio.to_thread(_put)

    async def delete(self, object_key: str) -> None:
        import asyncio

        client = self._new_client()
        # delete_object returns 204 even for non-existent keys — no error handling needed.
        await asyncio.to_thread(
            client.delete_object, Bucket=self._bucket, Key=object_key
        )

    async def exists(self, object_key: str) -> bool:
        """Return True if the object exists in S3; False if not found."""
        import asyncio

        from botocore.exceptions import ClientError

        client = self._new_client()
        try:
            await asyncio.to_thread(
                client.head_object, Bucket=self._bucket, Key=object_key
            )
            return True
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("404", "NoSuchKey"):
                return False
            raise

    async def head(self, object_key: str) -> dict[str, int | bool]:
        """Return {exists, size_bytes} for an object.

        Used by confirm_upload to verify existence and capture ContentLength
        in a single round-trip instead of calling exists() + a separate size fetch.
        """
        import asyncio

        from botocore.exceptions import ClientError

        client = self._new_client()
        try:
            resp = await asyncio.to_thread(
                client.head_object, Bucket=self._bucket, Key=object_key
            )
            return {"exists": True, "size_bytes": resp.get("ContentLength")}
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("404", "NoSuchKey"):
                return {"exists": False, "size_bytes": 0}
            raise

    async def download(self, object_key: str) -> bytes:
        """Download and return the full object body from S3."""
        import asyncio

        client = self._new_client()

        def _get() -> bytes:
            resp = client.get_object(Bucket=self._bucket, Key=object_key)
            return resp["Body"].read()  # type: ignore[no-any-return]

        return await asyncio.to_thread(_get)


_backend: StorageBackend | None = None


def get_storage_backend() -> StorageBackend:
    """Return the singleton S3 storage backend (initialised once from settings)."""
    global _backend
    if _backend is None:
        settings = get_settings()
        _backend = S3StorageBackend(
            bucket=settings.S3_BUCKET_NAME,
            region=settings.AWS_REGION,
            access_key_id=settings.AWS_ACCESS_KEY_ID,
            secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
    return _backend


def reset_storage_backend() -> None:
    """Reset the cached backend singleton — call in test teardown when switching backends."""
    global _backend
    _backend = None


def new_object_key(filename: str) -> str:
    """Generate a unique, path-safe object key for a new upload."""
    ext = os.path.splitext(filename)[1] if filename else ""
    return f"uploads/{uuid.uuid4()}{ext}"
