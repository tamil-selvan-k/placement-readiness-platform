"""Manual end-to-end check of the file API against a running server and its S3 bucket.

Not run by pytest. Use it before a release, with a TEST database and a TEST bucket.

    python scripts/verify_s3.py            # all checks
    python scripts/verify_s3.py --big      # also uploads 51 MB to test the size limit

Environment:
    API_URL  server address (default http://localhost:8000)

The server must be running with AV_INTERNAL_BASE_URL pointing at its own address
(for example http://127.0.0.1:8010 if it listens on port 8010); otherwise the scan
never completes and the checks that wait for it fail.
"""

from __future__ import annotations

import os
import sys
import time
import uuid

import httpx

API = os.environ.get("API_URL", "http://localhost:8000")
PDF = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
    b"trailer<</Root 1 0 R>>\n%%EOF\n"
)
results: list[bool] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def new_user() -> httpx.Client:
    """Each user gets their own client so their login cookies never mix."""
    client = httpx.Client(base_url=API, timeout=120)
    email, password = f"s3test-{uuid.uuid4().hex[:8]}@example.com", "TestPass!12345"
    body = {"email": email, "password": password}
    client.post("/auth/register", json={**body, "display_name": "S3 test"}).raise_for_status()
    client.post("/auth/login", json=body).raise_for_status()
    return client


def presign(me: httpx.Client, **extra: object) -> httpx.Response:
    body = {"filename": "note.pdf", "mime_type": "application/pdf", **extra}
    return me.post("/files/presign", json=body)


def wait_for_scan(me: httpx.Client, asset_id: str, seconds: int = 90) -> httpx.Response:
    """Poll until the background scan has finished (scan_status is no longer PENDING)."""
    end = time.time() + seconds
    while True:
        resp = me.get(f"/files/{asset_id}")
        if resp.status_code == 200 and resp.json().get("scan_status") != "PENDING":
            return resp
        if time.time() > end:
            return resp
        time.sleep(3)


def main() -> None:
    with httpx.Client(timeout=300) as s3:
        me, other = new_user(), new_user()

        r = presign(me)
        check("presign", r.status_code == 201, r.status_code)
        r.raise_for_status()
        aid, url = r.json()["asset_id"], r.json()["upload_url"]

        r = me.post(f"/files/{aid}/confirm")
        check("confirm before upload is rejected", r.status_code == 404, r.status_code)

        r = s3.put(url, content=PDF, headers={"Content-Type": "application/pdf"})
        check("upload to S3", r.status_code == 200, f"{r.status_code} {r.text[:200]}")

        r = other.post(f"/files/{aid}/confirm")
        check("other user cannot confirm", r.status_code == 403, r.status_code)
        r = me.post(f"/files/{aid}/confirm")
        check("confirm", r.status_code == 200, r.status_code)
        r = me.post(f"/files/{aid}/confirm")
        check("second confirm is rejected", r.status_code in (400, 422), r.status_code)

        r = me.get(f"/files/{aid}")
        pending_ok = r.status_code in (200, 409, 422) and not (
            r.status_code == 200 and r.json().get("download_url")
            and r.json().get("scan_status") == "PENDING"
        )
        check("no download link while scan is pending", pending_ok, r.status_code)
        r = me.get("/files")
        check("list works while a scan is pending", r.status_code == 200, r.status_code)

        r = wait_for_scan(me, aid)
        link = r.json().get("download_url") if r.status_code == 200 else None
        check("scan finishes and file becomes available", bool(link), f"{r.status_code} {r.text[:120]}")
        r = me.get("/files")
        listed = r.status_code == 200 and any(a["id"] == aid for a in r.json()["items"])
        check("list shows my file", listed, r.status_code)
        got = s3.get(link) if link else None
        check(
            "download returns same bytes",
            got is not None and got.content == PDF,
            got.status_code if got is not None else "no link",
        )

        r = other.get(f"/files/{aid}")
        check("other user cannot read", r.status_code == 403, r.status_code)
        r = other.delete(f"/files/{aid}")
        check("other user cannot delete", r.status_code == 403, r.status_code)

        r = presign(me, mime_type="application/x-sh")
        check("blocked file type", r.status_code in (400, 422), r.status_code)

        r = presign(me)
        bad = s3.put(r.json()["upload_url"], content=b"<p>x</p>", headers={"Content-Type": "text/html"})
        check("S3 rejects a different Content-Type", bad.status_code == 403, bad.status_code)

        r = presign(me, size_bytes=-5)
        check("negative size is rejected", r.status_code == 422, r.status_code)
        r = me.get("/files/not-a-uuid")
        check("bad ID gives 4xx", 400 <= r.status_code < 500, r.status_code)

        r = me.post("/files/upload", files={"file": ("p.html", b"<p>x</p>", "text/html")})
        check("legacy upload rejects HTML", r.status_code in (400, 422), r.status_code)

        if "--big" in sys.argv:
            r = presign(me)
            big_id = r.json()["asset_id"]
            s3.put(
                r.json()["upload_url"],
                content=b"0" * (51 * 1024 * 1024),
                headers={"Content-Type": "application/pdf"},
            )
            r = me.post(f"/files/{big_id}/confirm")
            check("51 MB upload is rejected", r.status_code >= 400, r.status_code)
            me.delete(f"/files/{big_id}")

        r = me.delete(f"/files/{aid}")
        check("delete", r.status_code == 204, r.status_code)
        r = me.get(f"/files/{aid}")
        check("deleted file is hidden", r.status_code == 404, r.status_code)
        if link:
            r = s3.get(link)
            check("object removed from S3", r.status_code in (403, 404), r.status_code)

    print(f"\n{sum(results)} passed, {len(results) - sum(results)} failed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
