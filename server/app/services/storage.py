"""Storage backend abstraction: local disk (dev) and S3 (production)."""

from __future__ import annotations

import contextlib
import os
import uuid
from typing import Protocol, runtime_checkable

from app.config import get_settings

_LOCAL_UPLOAD_DIR = "/tmp/uploads"
_LOCAL_BASE_URL_ENV = "LOCAL_STORAGE_BASE_URL"


@runtime_checkable
class StorageBackend(Protocol):
    """Protocol satisfied by both LocalStorageBackend and S3StorageBackend."""

    async def presign_put(
        self, object_key: str, mime_type: str, expires_in: int
    ) -> str: ...

    async def presign_get(self, object_key: str, expires_in: int) -> str: ...

    async def delete(self, object_key: str) -> None: ...

    async def exists(self, object_key: str) -> bool: ...

    async def head(self, object_key: str) -> dict[str, int | bool]: ...

    async def download(self, object_key: str) -> bytes: ...

    @property
    def bucket(self) -> str: ...

    @property
    def provider_name(self) -> str: ...


class LocalStorageBackend:
    """Dev-only backend that stores files in /tmp/uploads.

    presign_put returns a URL pointing at the server's own
    PUT /files/{asset_id}/content endpoint — the caller must replace
    the {asset_id} placeholder after the FileAsset row is created.
    presign_get similarly returns a template with _GET_PLACEHOLDER; callers
    substitute the real asset id before returning the URL to the client.
    """

    _PLACEHOLDER = "__ASSET_ID__"
    _GET_PLACEHOLDER = "__ASSET_ID_GET__"

    def __init__(self, base_url: str = "http://localhost:8000") -> None:
        self._base_url = base_url.rstrip("/")
        os.makedirs(_LOCAL_UPLOAD_DIR, exist_ok=True)

    @property
    def bucket(self) -> str:
        return "local"

    @property
    def provider_name(self) -> str:
        return "local"

    async def presign_put(
        self, object_key: str, mime_type: str, expires_in: int
    ) -> str:
        # Returns a template URL; callers substitute the asset id.
        return f"{self._base_url}/files/{self._PLACEHOLDER}/content"

    async def presign_get(self, object_key: str, expires_in: int) -> str:
        # Returns a template URL; get_download_url substitutes the real asset id.
        return f"{self._base_url}/files/{self._GET_PLACEHOLDER}/local-download"

    async def delete(self, object_key: str) -> None:
        path = os.path.join(_LOCAL_UPLOAD_DIR, object_key.replace("/", "_"))
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)

    async def exists(self, object_key: str) -> bool:
        path = os.path.join(_LOCAL_UPLOAD_DIR, object_key.replace("/", "_"))
        return os.path.exists(path)

    async def head(self, object_key: str) -> dict[str, int | bool]:
        path = os.path.join(_LOCAL_UPLOAD_DIR, object_key.replace("/", "_"))
        if not os.path.exists(path):
            return {"exists": False, "size_bytes": 0}
        return {"exists": True, "size_bytes": os.path.getsize(path)}

    async def download(self, object_key: str) -> bytes:
        return self.read_local(object_key) or b""

    def write_local(self, object_key: str, data: bytes) -> None:
        """Write raw bytes to local storage (used by PUT /files/{id}/content)."""
        os.makedirs(_LOCAL_UPLOAD_DIR, exist_ok=True)
        path = os.path.join(_LOCAL_UPLOAD_DIR, object_key.replace("/", "_"))
        with open(path, "wb") as fh:
            fh.write(data)

    def read_local(self, object_key: str) -> bytes | None:
        path = os.path.join(_LOCAL_UPLOAD_DIR, object_key.replace("/", "_"))
        if not os.path.exists(path):
            return None
        with open(path, "rb") as fh:
            return fh.read()


class S3StorageBackend:
    """Production backend using AWS S3 presigned URLs."""

    def __init__(
        self,
        bucket: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
    ) -> None:
        import boto3

        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            region_name=region,
            aws_access_key_id=access_key_id or None,
            aws_secret_access_key=secret_access_key or None,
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

    async def delete(self, object_key: str) -> None:
        import asyncio

        # delete_object makes an HTTP call — run off the event loop thread.
        # S3 delete_object returns 204 even for non-existent keys, no exception handling needed.
        await asyncio.to_thread(
            self._client.delete_object, Bucket=self._bucket, Key=object_key
        )

    async def exists(self, object_key: str) -> bool:
        """Return True if the object exists in S3; False if not found."""
        import asyncio

        from botocore.exceptions import ClientError

        try:
            await asyncio.to_thread(
                self._client.head_object, Bucket=self._bucket, Key=object_key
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

        try:
            resp = await asyncio.to_thread(
                self._client.head_object, Bucket=self._bucket, Key=object_key
            )
            return {"exists": True, "size_bytes": resp.get("ContentLength", 0)}
        except ClientError as exc:
            code = exc.response["Error"]["Code"]
            if code in ("404", "NoSuchKey"):
                return {"exists": False, "size_bytes": 0}
            raise

    async def download(self, object_key: str) -> bytes:
        """Download and return the full object body from S3."""
        import asyncio

        def _get() -> bytes:
            resp = self._client.get_object(Bucket=self._bucket, Key=object_key)
            return resp["Body"].read()  # type: ignore[no-any-return]

        return await asyncio.to_thread(_get)


_backend: StorageBackend | None = None


def get_storage_backend() -> StorageBackend:
    """Return the singleton storage backend (initialised once from settings)."""
    global _backend
    if _backend is None:
        settings = get_settings()
        if settings.STORAGE_BACKEND == "s3":
            _backend = S3StorageBackend(
                bucket=settings.S3_BUCKET_NAME,
                region=settings.AWS_REGION,
                access_key_id=settings.AWS_ACCESS_KEY_ID,
                secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            )
        else:
            base_url = os.environ.get(_LOCAL_BASE_URL_ENV, "http://localhost:8000")
            _backend = LocalStorageBackend(base_url=base_url)
    return _backend


def reset_storage_backend() -> None:
    """Reset the cached backend singleton — call in test teardown when switching backends."""
    global _backend
    _backend = None


def new_object_key(filename: str) -> str:
    """Generate a unique, path-safe object key for a new upload."""
    ext = os.path.splitext(filename)[1] if filename else ""
    return f"uploads/{uuid.uuid4()}{ext}"
