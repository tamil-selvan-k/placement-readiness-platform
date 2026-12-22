"""Unit tests for the S3-backed file attachment system.

Covers app/services/storage.py, app/services/files.py and app/routers/files.py.
No database, Redis or AWS access is needed: the DB session is a mock and the S3
client is replaced, so these tests run in CI as-is.

For a check against a real bucket see scripts/verify_s3.py.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from botocore.exceptions import ClientError
from fastapi import HTTPException, UploadFile
from httpx import ASGITransport, AsyncClient
from starlette.datastructures import Headers

from app.dependencies import get_db, require_active_user
from app.exceptions import NotFoundError, ValidationError
from app.main import app
from app.models.enums import FileScanStatus, FileUploadStatus
from app.models.file import FileAsset
from app.services import files as files_service
from app.services import storage
from app.services.outbox import OutboxPublisher
from app.services.storage import S3StorageBackend, new_object_key

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

USER_ID = uuid.uuid4()
OTHER_ID = uuid.uuid4()
PRESIGNED = "https://test-bucket.s3.amazonaws.com/uploads/x.txt?signed=1"


# ---------------------------------------------------------------------------
# Helpers and fixtures
# ---------------------------------------------------------------------------


def make_asset(
    owner: uuid.UUID = USER_ID,
    upload: FileUploadStatus = FileUploadStatus.UPLOADED,
    scan: FileScanStatus = FileScanStatus.CLEAN,
    **overrides: Any,
) -> FileAsset:
    fields: dict[str, Any] = {
        "id": uuid.uuid4(),
        "uploaded_by_user_id": owner,
        "storage_provider": "s3",
        "bucket_name": "test-bucket",
        "object_key": f"uploads/{uuid.uuid4()}.txt",
        "original_filename": "notes.txt",
        "mime_type": "text/plain",
        "size_bytes": 12,
        "upload_status": upload,
        "scan_status": scan,
        "presign_expires_at": datetime.now(UTC) + timedelta(hours=1),
        "created_at": datetime.now(UTC),
        "deleted_at": None,
    }
    fields.update(overrides)
    return FileAsset(**fields)


def result_of(obj: Any = None, *, count: int = 0, rows: list[Any] | None = None) -> MagicMock:
    """Build a mock SQLAlchemy result."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = obj
    result.scalar_one.return_value = count
    result.scalars.return_value.all.return_value = rows or []
    return result


def make_db() -> AsyncMock:
    db = AsyncMock()
    db.add = MagicMock()
    return db


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """A fake storage backend, used wherever the code asks for one."""
    fake = MagicMock()
    fake.provider_name = "s3"
    fake.bucket = "test-bucket"
    fake.presign_put = AsyncMock(return_value=PRESIGNED)
    fake.presign_get = AsyncMock(return_value=PRESIGNED)
    fake.head = AsyncMock(return_value={"exists": True, "size_bytes": 12})
    fake.upload = AsyncMock()
    fake.delete = AsyncMock()
    monkeypatch.setattr("app.services.files.get_storage_backend", lambda: fake)
    monkeypatch.setattr("app.services.storage.get_storage_backend", lambda: fake)
    return fake


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    publish = AsyncMock()
    monkeypatch.setattr(OutboxPublisher, "publish", publish)
    return publish


@pytest.fixture
async def api(backend: MagicMock, outbox: AsyncMock) -> AsyncGenerator[Any, None]:
    """Return (client, db). The caller is USER_ID."""
    db = make_db()
    user = MagicMock()
    user.id = USER_ID

    async def _db() -> AsyncGenerator[AsyncMock, None]:
        yield db

    app.dependency_overrides[require_active_user] = lambda: user
    app.dependency_overrides[get_db] = _db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, db
    finally:
        app.dependency_overrides.pop(require_active_user, None)
        app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# 1. services/storage.py - helpers and singleton
# ---------------------------------------------------------------------------


def test_new_object_key_has_uploads_prefix() -> None:
    assert new_object_key("file.pdf").startswith("uploads/")


def test_new_object_key_preserves_extension() -> None:
    assert new_object_key("resume.pdf").endswith(".pdf")


def test_new_object_key_without_extension_is_valid() -> None:
    key = new_object_key("file")
    assert key.startswith("uploads/")
    assert "." not in key


def test_new_object_key_is_unique() -> None:
    assert new_object_key("a.txt") != new_object_key("a.txt")


def test_new_object_key_ignores_directory_parts_of_filename() -> None:
    assert ".." not in new_object_key("../../etc/passwd")


def test_reset_storage_backend_clears_singleton() -> None:
    first = storage.get_storage_backend()
    storage.reset_storage_backend()
    assert storage.get_storage_backend() is not first
    storage.reset_storage_backend()


def test_get_storage_backend_returns_s3_backend() -> None:
    storage.reset_storage_backend()
    assert isinstance(storage.get_storage_backend(), S3StorageBackend)
    storage.reset_storage_backend()


# ---------------------------------------------------------------------------
# 2. services/storage.py - S3StorageBackend (S3 client replaced)
# ---------------------------------------------------------------------------


@pytest.fixture
def s3() -> tuple[S3StorageBackend, MagicMock]:
    backend = S3StorageBackend("test-bucket", "us-east-1", "AKIATESTKEY", "test-secret")
    client = MagicMock()
    backend._new_client = lambda: client  # type: ignore[method-assign]
    return backend, client


def client_error(code: str) -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": "x"}}, "HeadObject")


def test_s3_backend_reports_bucket_and_provider() -> None:
    backend = S3StorageBackend("test-bucket", "us-east-1", "", "")
    assert backend.bucket == "test-bucket"
    assert backend.provider_name == "s3"


async def test_s3_presign_put_url_targets_bucket_and_key() -> None:
    backend = S3StorageBackend("test-bucket", "us-east-1", "AKIATESTKEY", "test-secret")
    url = await backend.presign_put("uploads/abc.pdf", "application/pdf", 300)
    assert url.startswith("https://")
    assert "test-bucket" in url
    assert "uploads/abc.pdf" in url


async def test_s3_presign_get_url_targets_bucket_and_key() -> None:
    backend = S3StorageBackend("test-bucket", "us-east-1", "AKIATESTKEY", "test-secret")
    url = await backend.presign_get("uploads/abc.pdf", 300)
    assert "test-bucket" in url
    assert "uploads/abc.pdf" in url


async def test_s3_head_returns_size_when_object_exists(
    s3: tuple[S3StorageBackend, MagicMock],
) -> None:
    backend, client = s3
    client.head_object.return_value = {"ContentLength": 5}
    assert await backend.head("k") == {"exists": True, "size_bytes": 5}


async def test_s3_head_missing_object_reports_not_exists(
    s3: tuple[S3StorageBackend, MagicMock],
) -> None:
    backend, client = s3
    client.head_object.side_effect = client_error("404")
    assert (await backend.head("k"))["exists"] is False


async def test_s3_head_other_errors_are_raised(s3: tuple[S3StorageBackend, MagicMock]) -> None:
    backend, client = s3
    client.head_object.side_effect = client_error("403")
    with pytest.raises(ClientError):
        await backend.head("k")


async def test_s3_exists_true_and_false(s3: tuple[S3StorageBackend, MagicMock]) -> None:
    backend, client = s3
    client.head_object.return_value = {"ContentLength": 1}
    assert await backend.exists("k") is True
    client.head_object.side_effect = client_error("NoSuchKey")
    assert await backend.exists("k") is False


async def test_s3_upload_sends_bytes_with_content_type(
    s3: tuple[S3StorageBackend, MagicMock],
) -> None:
    backend, client = s3
    await backend.upload("k", b"data", "text/plain")
    client.put_object.assert_called_once_with(
        Bucket="test-bucket", Key="k", Body=b"data", ContentType="text/plain"
    )


async def test_s3_delete_calls_delete_object(s3: tuple[S3StorageBackend, MagicMock]) -> None:
    backend, client = s3
    await backend.delete("k")
    client.delete_object.assert_called_once_with(Bucket="test-bucket", Key="k")


async def test_s3_download_returns_object_body(s3: tuple[S3StorageBackend, MagicMock]) -> None:
    backend, client = s3
    client.get_object.return_value = {"Body": BytesIO(b"hello")}
    assert await backend.download("k") == b"hello"


# ---------------------------------------------------------------------------
# 3. services/files.py - create_presign
# ---------------------------------------------------------------------------


async def test_create_presign_returns_pending_asset_and_url(backend: MagicMock) -> None:
    db = make_db()
    asset, url = await files_service.create_presign(db, "a.txt", "text/plain", USER_ID)
    assert url == PRESIGNED
    assert asset.upload_status == FileUploadStatus.PENDING
    assert asset.scan_status == FileScanStatus.PENDING
    assert asset.bucket_name == "test-bucket"
    assert asset.object_key.startswith("uploads/")
    db.add.assert_called_once_with(asset)
    db.commit.assert_awaited()


async def test_create_presign_sets_future_expiry(backend: MagicMock) -> None:
    asset, _ = await files_service.create_presign(make_db(), "a.txt", "text/plain", USER_ID)
    assert asset.presign_expires_at is not None
    assert asset.presign_expires_at > datetime.now(UTC)


async def test_create_presign_size_defaults_to_zero(backend: MagicMock) -> None:
    asset, _ = await files_service.create_presign(make_db(), "a.txt", "text/plain", USER_ID)
    assert asset.size_bytes == 0


async def test_create_presign_records_declared_size(backend: MagicMock) -> None:
    asset, _ = await files_service.create_presign(
        make_db(), "a.txt", "text/plain", USER_ID, size_bytes=1024
    )
    assert asset.size_bytes == 1024


async def test_create_presign_rejects_disallowed_mime(backend: MagicMock) -> None:
    with pytest.raises(ValidationError):
        await files_service.create_presign(make_db(), "a.sh", "application/x-sh", USER_ID)
    backend.presign_put.assert_not_awaited()


async def test_create_presign_rejects_declared_size_over_scan_limit(backend: MagicMock) -> None:
    with pytest.raises(ValidationError):
        await files_service.create_presign(
            make_db(), "a.txt", "text/plain", USER_ID, size_bytes=10**9
        )


# ---------------------------------------------------------------------------
# 4. services/files.py - confirm_upload
# ---------------------------------------------------------------------------


async def test_confirm_upload_moves_pending_to_uploaded(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    asset = make_asset(upload=FileUploadStatus.PENDING, scan=FileScanStatus.PENDING)
    result = await files_service.confirm_upload(make_db(), asset)
    assert result.upload_status == FileUploadStatus.UPLOADED
    assert result.scan_status == FileScanStatus.PENDING
    backend.head.assert_awaited_once_with(asset.object_key)


async def test_confirm_upload_queues_scan_event(backend: MagicMock, outbox: AsyncMock) -> None:
    asset = make_asset(upload=FileUploadStatus.PENDING, scan=FileScanStatus.PENDING)
    await files_service.confirm_upload(make_db(), asset)
    outbox.assert_awaited_once()
    assert outbox.await_args is not None
    assert outbox.await_args.kwargs["event_type"] == "file.uploaded"
    assert outbox.await_args.kwargs["idempotency_key"] == f"file.uploaded:{asset.id}"


async def test_confirm_upload_takes_size_from_storage(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    backend.head.return_value = {"exists": True, "size_bytes": 4096}
    asset = make_asset(upload=FileUploadStatus.PENDING, size_bytes=0)
    result = await files_service.confirm_upload(make_db(), asset)
    assert result.size_bytes == 4096


async def test_confirm_upload_accepts_zero_length_object(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    backend.head.return_value = {"exists": True, "size_bytes": 0}
    asset = make_asset(upload=FileUploadStatus.PENDING, size_bytes=99)
    result = await files_service.confirm_upload(make_db(), asset)
    assert result.size_bytes == 0


async def test_confirm_upload_explicit_size_overrides_storage(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    asset = make_asset(upload=FileUploadStatus.PENDING)
    result = await files_service.confirm_upload(make_db(), asset, size_bytes=1024)
    assert result.size_bytes == 1024


async def test_confirm_upload_rejects_object_missing_from_storage(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    backend.head.return_value = {"exists": False, "size_bytes": 0}
    asset = make_asset(upload=FileUploadStatus.PENDING)
    with pytest.raises(NotFoundError):
        await files_service.confirm_upload(make_db(), asset)
    assert asset.upload_status == FileUploadStatus.PENDING


async def test_confirm_upload_rejects_non_pending_asset(backend: MagicMock) -> None:
    asset = make_asset(upload=FileUploadStatus.UPLOADED)
    with pytest.raises(ValidationError):
        await files_service.confirm_upload(make_db(), asset)


async def test_confirm_upload_rejects_expired_presign(backend: MagicMock) -> None:
    asset = make_asset(
        upload=FileUploadStatus.PENDING,
        presign_expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    with pytest.raises(ValidationError):
        await files_service.confirm_upload(make_db(), asset)


@pytest.mark.xfail(
    strict=True,
    reason="Known gap: the stored object size is never compared with MAX_FILE_SIZE on confirm",
)
async def test_confirm_upload_rejects_stored_object_over_size_limit(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    backend.head.return_value = {"exists": True, "size_bytes": files_service.MAX_FILE_SIZE + 1}
    asset = make_asset(upload=FileUploadStatus.PENDING)
    with pytest.raises(ValidationError):
        await files_service.confirm_upload(make_db(), asset)


# ---------------------------------------------------------------------------
# 5. services/files.py - get_download_url
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "upload",
    [FileUploadStatus.UPLOADED, FileUploadStatus.PROCESSING, FileUploadStatus.PROCESSED],
)
async def test_download_url_given_for_clean_uploaded_file(
    backend: MagicMock, upload: FileUploadStatus
) -> None:
    asset = make_asset(upload=upload, scan=FileScanStatus.CLEAN)
    assert await files_service.get_download_url(asset) == PRESIGNED


@pytest.mark.parametrize("upload", [FileUploadStatus.PENDING, FileUploadStatus.FAILED])
async def test_download_url_withheld_when_upload_not_complete(
    backend: MagicMock, upload: FileUploadStatus
) -> None:
    asset = make_asset(upload=upload, scan=FileScanStatus.CLEAN)
    assert await files_service.get_download_url(asset) is None


@pytest.mark.parametrize(
    "scan",
    [FileScanStatus.PENDING, FileScanStatus.FAILED, FileScanStatus.QUARANTINED],
)
async def test_download_url_withheld_unless_scan_is_clean(
    backend: MagicMock, scan: FileScanStatus
) -> None:
    asset = make_asset(upload=FileUploadStatus.UPLOADED, scan=scan)
    assert await files_service.get_download_url(asset) is None
    backend.presign_get.assert_not_awaited()


# ---------------------------------------------------------------------------
# 6. services/files.py - status helpers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("helper", "expected"),
    [
        (files_service.mark_processing, FileUploadStatus.PROCESSING),
        (files_service.mark_processed, FileUploadStatus.PROCESSED),
        (files_service.mark_failed, FileUploadStatus.FAILED),
    ],
)
async def test_status_helpers_set_status_and_commit(helper: Any, expected: Any) -> None:
    db = make_db()
    asset = make_asset(upload=FileUploadStatus.UPLOADED)
    result = await helper(db, asset)
    assert result.upload_status == expected
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# 7. services/files.py - upload_file (server-side upload)
# ---------------------------------------------------------------------------


def make_upload(data: bytes, name: str, content_type: str) -> UploadFile:
    return UploadFile(
        file=BytesIO(data), filename=name, headers=Headers({"content-type": content_type})
    )


async def test_upload_file_stores_object_and_creates_asset(
    backend: MagicMock, outbox: AsyncMock
) -> None:
    db = make_db()
    asset = await files_service.upload_file(db, make_upload(b"hello", "a.txt", "text/plain"), USER_ID)
    backend.upload.assert_awaited_once()
    assert asset.size_bytes == 5
    assert asset.upload_status == FileUploadStatus.UPLOADED
    assert asset.scan_status == FileScanStatus.PENDING
    assert asset.checksum_sha256 == (
        "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    )
    outbox.assert_awaited_once()


async def test_upload_file_rejects_html(backend: MagicMock) -> None:
    with pytest.raises(ValidationError):
        await files_service.upload_file(
            make_db(), make_upload(b"<p>x</p>", "p.html", "text/html"), USER_ID
        )
    backend.upload.assert_not_awaited()


async def test_upload_file_rejects_oversize(
    backend: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.files.MAX_FILE_SIZE", 10)
    with pytest.raises(ValidationError):
        await files_service.upload_file(
            make_db(), make_upload(b"x" * 11, "a.txt", "text/plain"), USER_ID
        )


async def test_upload_file_storage_failure_returns_500(backend: MagicMock) -> None:
    backend.upload.side_effect = RuntimeError("S3 down")
    with pytest.raises(HTTPException) as exc:
        await files_service.upload_file(
            make_db(), make_upload(b"hello", "a.txt", "text/plain"), USER_ID
        )
    assert exc.value.status_code == 500


# ---------------------------------------------------------------------------
# 8. routers/files.py - POST /files/presign
# ---------------------------------------------------------------------------

PRESIGN_BODY = {"filename": "a.txt", "mime_type": "text/plain"}


async def test_presign_returns_201_with_asset_and_url(
    api: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = api
    asset = make_asset(upload=FileUploadStatus.PENDING, scan=FileScanStatus.PENDING)
    monkeypatch.setattr(
        "app.routers.files.create_presign", AsyncMock(return_value=(asset, PRESIGNED))
    )
    resp = await client.post("/files/presign", json=PRESIGN_BODY)
    assert resp.status_code == 201
    body = resp.json()
    assert body["asset_id"] == str(asset.id)
    assert body["upload_url"] == PRESIGNED
    assert body["upload_method"] == "PUT"


async def test_presign_disallowed_mime_is_422(api: Any) -> None:
    client, _ = api
    resp = await client.post(
        "/files/presign", json={"filename": "a.sh", "mime_type": "application/x-sh"}
    )
    assert resp.status_code == 422


async def test_presign_declared_size_over_limit_is_422(api: Any) -> None:
    client, _ = api
    resp = await client.post("/files/presign", json={**PRESIGN_BODY, "size_bytes": 10**9})
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "bad",
    [
        {"filename": "a.txt"},
        {"mime_type": "text/plain"},
        {**PRESIGN_BODY, "size_bytes": -5},
        {**PRESIGN_BODY, "filename": "   "},
        {**PRESIGN_BODY, "filename": "a" * 300},
    ],
)
async def test_presign_invalid_body_is_422(api: Any, bad: dict[str, Any]) -> None:
    client, _ = api
    assert (await client.post("/files/presign", json=bad)).status_code == 422


async def test_presign_requires_authentication(backend: MagicMock) -> None:
    async def _db() -> AsyncGenerator[AsyncMock, None]:
        yield make_db()

    app.dependency_overrides[get_db] = _db
    try:
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post("/files/presign", json=PRESIGN_BODY)
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert resp.status_code in (401, 403)


# ---------------------------------------------------------------------------
# 9. routers/files.py - POST /files/{id}/confirm
# ---------------------------------------------------------------------------


async def test_confirm_returns_200_and_uploaded_status(api: Any) -> None:
    client, db = api
    asset = make_asset(upload=FileUploadStatus.PENDING, scan=FileScanStatus.PENDING)
    db.execute.return_value = result_of(asset)
    resp = await client.post(f"/files/{asset.id}/confirm")
    assert resp.status_code == 200
    assert resp.json()["upload_status"] == "UPLOADED"
    assert resp.json()["size_bytes"] == 12


async def test_confirm_other_users_file_is_403(api: Any) -> None:
    client, db = api
    asset = make_asset(owner=OTHER_ID, upload=FileUploadStatus.PENDING)
    db.execute.return_value = result_of(asset)
    resp = await client.post(f"/files/{asset.id}/confirm")
    assert resp.status_code == 403
    assert asset.upload_status == FileUploadStatus.PENDING


async def test_confirm_twice_is_rejected(api: Any) -> None:
    client, db = api
    asset = make_asset(upload=FileUploadStatus.UPLOADED)
    db.execute.return_value = result_of(asset)
    resp = await client.post(f"/files/{asset.id}/confirm")
    assert resp.status_code in (400, 422)


async def test_confirm_unknown_asset_is_404(api: Any) -> None:
    client, db = api
    db.execute.return_value = result_of(None)
    assert (await client.post(f"/files/{uuid.uuid4()}/confirm")).status_code == 404


async def test_confirm_when_object_never_uploaded_is_404(api: Any, backend: MagicMock) -> None:
    client, db = api
    backend.head.return_value = {"exists": False, "size_bytes": 0}
    asset = make_asset(upload=FileUploadStatus.PENDING)
    db.execute.return_value = result_of(asset)
    assert (await client.post(f"/files/{asset.id}/confirm")).status_code == 404


async def test_confirm_links_pdf_to_student_resume(api: Any) -> None:
    client, db = api
    asset = make_asset(
        upload=FileUploadStatus.PENDING,
        original_filename="cv.pdf",
        mime_type="application/pdf",
    )
    profile = MagicMock()
    profile.id = uuid.uuid4()
    db.execute.side_effect = [result_of(asset), result_of(profile)]
    resp = await client.post(f"/files/{asset.id}/confirm")
    assert resp.status_code == 200
    assert profile.resume_file_asset_id == asset.id


# ---------------------------------------------------------------------------
# 10. routers/files.py - GET /files and GET /files/{id}
# ---------------------------------------------------------------------------


async def test_list_empty(api: Any) -> None:
    client, db = api
    db.execute.side_effect = [result_of(count=0), result_of(rows=[])]
    resp = await client.get("/files")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0, "limit": 50, "offset": 0}


async def test_list_returns_download_url_only_for_clean_files(api: Any) -> None:
    client, db = api
    clean = make_asset(scan=FileScanStatus.CLEAN)
    pending = make_asset(scan=FileScanStatus.PENDING)
    db.execute.side_effect = [result_of(count=2), result_of(rows=[clean, pending])]
    resp = await client.get("/files")
    assert resp.status_code == 200
    urls = {item["id"]: item["download_url"] for item in resp.json()["items"]}
    assert urls[str(clean.id)] == PRESIGNED
    assert urls[str(pending.id)] is None


async def test_list_survives_a_file_waiting_for_its_scan(api: Any) -> None:
    """Regression: a pending scan used to make the whole list return 422."""
    client, db = api
    pending = make_asset(upload=FileUploadStatus.UPLOADED, scan=FileScanStatus.PENDING)
    db.execute.side_effect = [result_of(count=1), result_of(rows=[pending])]
    assert (await client.get("/files")).status_code == 200


@pytest.mark.parametrize("params", ["limit=0", "limit=201", "offset=-1", "limit=abc"])
async def test_list_rejects_bad_paging(api: Any, params: str) -> None:
    client, _ = api
    assert (await client.get(f"/files?{params}")).status_code == 422


async def test_get_returns_asset_with_download_url(api: Any) -> None:
    client, db = api
    asset = make_asset()
    db.execute.return_value = result_of(asset)
    resp = await client.get(f"/files/{asset.id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == str(asset.id)
    assert body["original_filename"] == "notes.txt"
    assert body["download_url"] == PRESIGNED


async def test_get_withholds_url_while_scan_pending(api: Any) -> None:
    client, db = api
    asset = make_asset(scan=FileScanStatus.PENDING)
    db.execute.return_value = result_of(asset)
    resp = await client.get(f"/files/{asset.id}")
    assert resp.status_code == 200
    assert resp.json()["download_url"] is None
    assert resp.json()["scan_status"] == "PENDING"


async def test_get_withholds_url_for_quarantined_file(api: Any) -> None:
    client, db = api
    asset = make_asset(scan=FileScanStatus.QUARANTINED)
    db.execute.return_value = result_of(asset)
    assert (await client.get(f"/files/{asset.id}")).json()["download_url"] is None


async def test_get_other_users_file_is_403(api: Any) -> None:
    client, db = api
    asset = make_asset(owner=OTHER_ID)
    db.execute.return_value = result_of(asset)
    assert (await client.get(f"/files/{asset.id}")).status_code == 403


async def test_get_unknown_or_deleted_asset_is_404(api: Any) -> None:
    client, db = api
    db.execute.return_value = result_of(None)
    assert (await client.get(f"/files/{uuid.uuid4()}")).status_code == 404


# ---------------------------------------------------------------------------
# 11. routers/files.py - DELETE /files/{id}
# ---------------------------------------------------------------------------


async def test_delete_removes_object_and_soft_deletes_row(api: Any, backend: MagicMock) -> None:
    client, db = api
    asset = make_asset()
    db.execute.side_effect = [result_of(asset), result_of(None), MagicMock()]
    resp = await client.delete(f"/files/{asset.id}")
    assert resp.status_code == 204
    backend.delete.assert_awaited_once_with(asset.object_key)
    assert asset.deleted_at is not None
    db.commit.assert_awaited()


async def test_delete_clears_resume_link(api: Any) -> None:
    client, db = api
    asset = make_asset()
    profile = MagicMock()
    profile.resume_file_asset_id = asset.id
    db.execute.side_effect = [result_of(asset), result_of(profile), MagicMock()]
    assert (await client.delete(f"/files/{asset.id}")).status_code == 204
    assert profile.resume_file_asset_id is None


async def test_delete_other_users_file_is_403(api: Any, backend: MagicMock) -> None:
    client, db = api
    asset = make_asset(owner=OTHER_ID)
    db.execute.return_value = result_of(asset)
    assert (await client.delete(f"/files/{asset.id}")).status_code == 403
    backend.delete.assert_not_awaited()
    assert asset.deleted_at is None


async def test_delete_unknown_or_already_deleted_is_404(api: Any) -> None:
    client, db = api
    db.execute.return_value = result_of(None)
    assert (await client.delete(f"/files/{uuid.uuid4()}")).status_code == 404


async def test_delete_storage_failure_leaves_row_untouched(api: Any, backend: MagicMock) -> None:
    client, db = api
    backend.delete.side_effect = RuntimeError("S3 down")
    asset = make_asset()
    db.execute.return_value = result_of(asset)
    resp = await client.delete(f"/files/{asset.id}")
    assert resp.status_code == 500
    assert asset.deleted_at is None
    db.commit.assert_not_awaited()


# ---------------------------------------------------------------------------
# 12. routers/files.py - POST /files/upload (multipart)
# ---------------------------------------------------------------------------


async def test_upload_html_is_rejected(api: Any) -> None:
    client, _ = api
    resp = await client.post(
        "/files/upload", files={"file": ("p.html", b"<p>x</p>", "text/html")}
    )
    assert resp.status_code == 422


async def test_upload_oversize_is_rejected(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api
    monkeypatch.setattr("app.routers.files.MAX_FILE_SIZE", 10)
    resp = await client.post(
        "/files/upload", files={"file": ("a.txt", b"x" * 11, "text/plain")}
    )
    assert resp.status_code == 422


async def test_upload_text_file_returns_201(api: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api
    asset = make_asset(scan=FileScanStatus.PENDING)
    monkeypatch.setattr("app.routers.files.upload_file", AsyncMock(return_value=asset))
    resp = await client.post(
        "/files/upload", files={"file": ("notes.txt", b"hello", "text/plain")}
    )
    assert resp.status_code == 201
    assert resp.json()["id"] == str(asset.id)
    assert resp.json()["scan_status"] == "PENDING"
