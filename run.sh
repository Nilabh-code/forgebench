#!/usr/bin/env bash
# ForgeBench one-shot: build web if stale (best-effort) → serve on :8330.
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8330}"

# Build the frontend when web/dist is missing and npm exists — warn, don't fail.
if [ ! -d web/dist ] && command -v npm >/dev/null 2>&1; then
  echo "[run.sh] web/dist missing — building frontend (best-effort)"
  (
    cd web
    if [ -f package-lock.json ]; then npm ci; else npm install; fi
    npm run build
  ) || echo "[run.sh] WARNING: frontend build failed — serving API only" >&2
fi

exec .venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port "$PORT"