"""
Seed E2E test users and verify they are accessible via the API.

Usage (from server/ with venv active):
    python scripts/seed_e2e_users.py

Environment variables:
    DATABASE_URL  — overrides the default from app.config (required in CI)
    BASE_URL      — backend base URL to verify login (default: http://localhost:8000)

Why direct DB, not POST /auth/register:
    /auth/register always assigns the STUDENT role.  Trainer (ADMIN) and
    Super Admin (SUPER_ADMIN) roles must be assigned directly in the database.
    This script reuses the idempotent helpers from scripts/seed.py.
"""

import asyncio
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.seed import seed  # noqa: E402

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")

ACCOUNTS = [
    {"email": "superadmin@prp.com", "password": "SuperAdmin@123"},
    {"email": "trainer@prp.com",    "password": "Trainer@123"},
    {"email": "alice.kumar@prp.com","password": "Student@123"},
    {"email": "bob.rajan@prp.com",  "password": "Student@123"},
]


def _login(email: str, password: str) -> bool:
    """POST /auth/login and return True on success."""
    payload = json.dumps({"email": email, "password": password}).encode()
    req = urllib.request.Request(
        f"{BASE_URL}/auth/login",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return bool(resp.status == 200)
    except urllib.error.HTTPError as e:
        print(f"  login failed for {email}: HTTP {e.code}", file=sys.stderr)
        return False
    except Exception as e:
        print(f"  login error for {email}: {e}", file=sys.stderr)
        return False


async def main() -> None:
    print("==> Seeding E2E users (idempotent)…")
    await seed(reset=False)

    print("\n==> Verifying login for all E2E accounts…")
    all_ok = True
    for acct in ACCOUNTS:
        ok = _login(acct["email"], acct["password"])
        status = "✅" if ok else "❌"
        print(f"  {status}  {acct['email']}")
        if not ok:
            all_ok = False

    if not all_ok:
        print("\nERROR: one or more accounts failed login verification", file=sys.stderr)
        sys.exit(1)

    print("\nAll E2E accounts seeded and verified.")


if __name__ == "__main__":
    asyncio.run(main())
