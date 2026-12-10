#!/usr/bin/env bash
# trivy-scan.sh — Run Trivy security scans across all services.
# Usage: bash scripts/trivy-scan.sh
# Requires trivy in PATH. Install: https://aquasecurity.github.io/trivy/latest/getting-started/installation/

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TRIVY_OPTS="--config ${REPO_ROOT}/trivy.yaml --ignorefile ${REPO_ROOT}/.trivyignore --no-progress"
FAILED=0

run_scan() {
  local label="$1"
  local target="$2"
  echo ""
  echo "════════════════════════════════════════════════════════════"
  echo "  Trivy scan: ${label}"
  echo "  Target    : ${target}"
  echo "════════════════════════════════════════════════════════════"
  if ! trivy fs ${TRIVY_OPTS} "${target}"; then
    FAILED=1
  fi
}

# Full filesystem scan (secrets + embedded vulns)
run_scan "Full filesystem" "${REPO_ROOT}"

# Per-service dependency manifests
run_scan "client — npm"                    "${REPO_ROOT}/client/package.json"
run_scan "server — pip"                   "${REPO_ROOT}/server/requirements.txt"
run_scan "transcription-service — pip"    "${REPO_ROOT}/transcription-service/requirements.txt"

echo ""
if [ "${FAILED}" -ne 0 ]; then
  echo "✖  One or more Trivy scans found CRITICAL/HIGH issues. Review output above."
  exit 1
else
  echo "✔  All Trivy scans passed."
fi
