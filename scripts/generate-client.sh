#!/usr/bin/env bash
# Regenerate the frontend's API client from the FastAPI code.
#
#   scripts/generate-client.sh           regenerate in place
#   scripts/generate-client.sh --check   also fail if the committed client was stale
#   scripts/generate-client.sh --diff    fail if stale or hand-edited; changes nothing
#
# Run it after every change to a route or a schema. The schema is read from
# the code itself, so no server needs to be running.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCHEMA="$ROOT/frontend/openapi.json"
CLIENT="$ROOT/frontend/src/client"

# The locked generator only. A bare `npx openapi-ts` downloads and runs an
# unrelated package of that name when node_modules is missing.
OPENAPI_TS="$ROOT/frontend/node_modules/.bin/openapi-ts"
if [ ! -x "$OPENAPI_TS" ] && [ "${1:-}" != "--help" ] && [ "${1:-}" != "-h" ]; then
  echo "frontend dependencies are not installed. Fix: (cd frontend && npm ci)" >&2
  exit 1
fi

generate() {
  # Write to a temp file first: a failing export must not leave a truncated
  # schema behind for the generator to choke on.
  (cd "$ROOT/backend" && uv run --locked python scripts/export_openapi.py) > "$SCHEMA.tmp"
  mv "$SCHEMA.tmp" "$SCHEMA"
  (cd "$ROOT/frontend" && "$OPENAPI_TS" --silent)
}

case "${1:-}" in
  -h | --help)
    sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
    ;;
  "")
    generate
    echo "Client regenerated in frontend/src/client"
    ;;
  --check)
    before="$(mktemp -d)"
    trap 'rm -rf "$before"' EXIT
    mkdir "$before/client"
    cp "$SCHEMA" "$before/openapi.json" 2>/dev/null || true
    cp -R "$CLIENT/." "$before/client" 2>/dev/null || true
    generate
    if ! diff -r "$before/openapi.json" "$SCHEMA" || ! diff -r "$before/client" "$CLIENT"; then
      echo
      echo "The committed API client did not match the backend code." >&2
      echo "It has been regenerated in place: review and commit the change." >&2
      exit 1
    fi
    echo "API client matches the backend code"
    ;;
  --diff)
    # Generate into a scratch directory and compare, leaving the tree alone:
    # fast enough for scripts/check-fast.sh and safe to run mid-change.
    fresh="$(mktemp -d)"
    trap 'rm -rf "$fresh"' EXIT
    (cd "$ROOT/backend" && uv run --locked python scripts/export_openapi.py) > "$fresh/openapi.json"
    (cd "$ROOT/frontend" && OPENAPI_TS_INPUT="$fresh/openapi.json" OPENAPI_TS_OUTPUT="$fresh/client" "$OPENAPI_TS" --silent)
    if ! diff -r "$fresh/openapi.json" "$SCHEMA" >/dev/null || ! diff -r "$fresh/client" "$CLIENT" >/dev/null; then
      echo "FAIL [contract] frontend/openapi.json or frontend/src/client does not match the backend code." >&2
      echo "  Fix: run scripts/generate-client.sh. Never edit those files by hand: change the" >&2
      echo "       backend route or schema, then regenerate." >&2
      echo "  Why: docs/adr/0001-initial-architecture.md, 'API contract'" >&2
      exit 1
    fi
    echo "API client matches the backend code"
    ;;
  *)
    echo "usage: $0 [--check|--diff]" >&2
    exit 2
    ;;
esac
