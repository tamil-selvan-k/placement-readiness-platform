#!/usr/bin/env bash
# run-integration-tests.sh
#
# End-to-end integration test runner.
#
# Usage:
#   bash scripts/run-integration-tests.sh                 # run all integration tests
#   bash scripts/run-integration-tests.sh tests/test_ws.py  # single file
#
# What it does:
#   1. Activates the server virtualenv.
#   2. Runs pytest --integration (conftest.py auto-starts any stopped services,
#      registers a test student, and injects credentials into the tests).
#
# Optional env overrides (all have sensible defaults):
#   TEST_SERVER_URL   default: http://localhost:8000
#   TEST_TS_URL       default: http://localhost:8001
#   TEST_EMAIL        default: auto-generated per run
#   TEST_PASSWORD     default: auto-generated per run
#   WS_TEST_ATTEMPT_ID  skip auto-create; use this existing attempt
#
# Example: reuse an existing user and a pre-created attempt
#   TEST_EMAIL=alice@example.com TEST_PASSWORD=Secret1! \
#   WS_TEST_ATTEMPT_ID=<uuid> \
#   bash scripts/run-integration-tests.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
VENV="$SERVER_DIR/.venv/bin/activate"

if [[ ! -f "$VENV" ]]; then
  echo "Error: virtualenv not found at $VENV"
  echo "Run: cd server && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt -r dev-requirements.txt"
  exit 1
fi

# shellcheck source=/dev/null
source "$VENV"

cd "$SERVER_DIR"

TARGET="${1:-tests/}"

echo "=== Integration test run: $TARGET ==="
python -m pytest "$TARGET" --integration -v "$@"
