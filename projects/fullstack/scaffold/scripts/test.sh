#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PULSEBOARD_PYTHON:-python3}"
PYTHONPATH="$ROOT" "$PY" -m pytest -p no:cacheprovider -q "$ROOT/backend/tests"
(cd "$ROOT/frontend" && npm run typecheck && npm test)
