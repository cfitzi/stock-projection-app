#!/usr/bin/env bash
# Single source of truth for quality gates: CI runs exactly this script.
# Green here plus a clean review means done. There is no third state.
#
# Never weaken a gate to pass it. Thresholds live in backend/pyproject.toml
# and the frontend configs; changing one requires an ADR (docs/adr).
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in
  -h | --help)
    sed -n '2,6p' "$(basename "$0")" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
PY="uv run --project backend --locked python"

# The seeded-violation suite works on a copy of the tree, so it runs alongside
# the gates and reports at the end.
seeded_log="$(mktemp)"
$PY scripts/checks/seeded_violations.py >"$seeded_log" 2>&1 &
seeded_pid=$!
trap 'kill "$seeded_pid" 2>/dev/null || true; rm -f "$seeded_log"' EXIT

step "guardrails: gates are locked to an ADR"
scripts/gates-lock.sh --check

step "guardrails: structure"
$PY scripts/checks/structure.py

step "contract: generated API client matches the backend"
scripts/generate-client.sh --check

backend/verify.sh
frontend/verify.sh

step "guardrails: agent documents, pointers and skills"
$PY scripts/checks/docs.py

step "guardrails: every rule still catches its violation"
seeded_status=0
wait "$seeded_pid" || seeded_status=$?
cat "$seeded_log"
[ "$seeded_status" = "0" ] || exit "$seeded_status"

printf '\n\033[1;32mALL GATES GREEN\033[0m\n'
