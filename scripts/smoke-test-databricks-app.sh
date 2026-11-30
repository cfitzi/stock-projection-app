#!/usr/bin/env bash
# Build the Databricks deploy tree, install it and start it the way Databricks
# Apps do, then check that it serves the API and the frontend. CI runs exactly
# this script before the deploy branch is published.
#
#   scripts/smoke-test-databricks-app.sh
#
# See docs/adr/0003-databricks-apps.md.
set -euo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
  -h | --help)
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac
exec uv run --project backend --locked python scripts/smoke_test_databricks_app.py
