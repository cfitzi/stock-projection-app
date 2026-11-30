#!/usr/bin/env bash
# Create a feature with the architecture already satisfied: package, router
# mounted in the composition root, tests, regenerated API client and, with
# --frontend, a composed component. Nothing else needs registering.
#
#   scripts/new-feature.sh <name> [--frontend]     name in snake_case
#
# See docs/adr/0002-agent-guardrails.md, 'Scaffold'.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x frontend/node_modules/.bin/prettier ]; then
  echo "frontend dependencies are not installed. Fix: (cd frontend && npm ci)" >&2
  exit 1
fi
exec uv run --project backend --locked python scripts/new_feature.py "$@"
