#!/usr/bin/env bash
# install-hooks.sh — Install git hooks from scripts/ into .git/hooks/.
# Run once after cloning: bash scripts/install-hooks.sh
set -euo pipefail

REPO_ROOT="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
HOOKS_DIR="$(git -C "$REPO_ROOT" rev-parse --path-format=absolute --git-path hooks)"
SCRIPTS_DIR="$REPO_ROOT/scripts"

mkdir -p "$HOOKS_DIR"

install_hook() {
  local name="$1"
  ln -sf "$SCRIPTS_DIR/$name" "$HOOKS_DIR/$name"
  echo "Installed $name"
}

install_hook pre-commit

echo "All hooks installed."
