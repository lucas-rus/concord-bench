#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
if command -v pytest >/dev/null 2>&1; then
  PYTHONPATH="$ROOT" "$PYTHON" -m pytest -q backend/tests
else
  PYTHONPATH="$ROOT" "$PYTHON" -m pytest -q backend/tests
fi

# Locate tsc (local frontend/node_modules, parent node_modules, or PATH)
TSC="${TRACKHUB_TSC:-}"
if [ -z "$TSC" ]; then
  for cand in \
    "$ROOT/frontend/node_modules/.bin/tsc" \
    "$ROOT/node_modules/.bin/tsc" \
    "$HOME/bsc/node_modules/.bin/tsc" \
    "$(command -v tsc 2>/dev/null || true)"; do
    if [ -n "$cand" ] && [ -x "$cand" ]; then
      TSC="$cand"
      break
    fi
  done
fi
if [ -z "$TSC" ]; then
  echo "ERROR: tsc not found" >&2
  exit 1
fi

"$TSC" -p "$ROOT/frontend/tsconfig.json"
node --import "$ROOT/scripts/ts-alias.mjs" --test "$ROOT"/frontend/dist/tests/*.test.js
