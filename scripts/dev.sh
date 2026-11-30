#!/usr/bin/env bash
# Local development: API with auto-reload on :8000, Vite with hot module
# replacement on :5173. Open http://localhost:5173; Vite proxies /api to the
# API, so the browser sees one origin exactly as it does in production.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# Stop both servers when the script exits or is interrupted (Ctrl-C).
trap 'kill 0' EXIT

(cd "$ROOT/backend" && uv run uvicorn app.main:create_app --factory --reload --port 8000) &
(cd "$ROOT/frontend" && npm run dev) &
wait
