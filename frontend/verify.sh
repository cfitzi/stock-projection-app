#!/usr/bin/env bash
# Frontend quality gates. The root verify.sh and CI run exactly this script.
#
# Never weaken a gate to pass it (thresholds live in the configs; changes
# require an ADR). SKIP_AUDIT=1 skips the network-dependent dependency audit
# for offline work. CI must never set it.
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in
  -h | --help)
    sed -n '2,6p' "$(basename "$0")" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

step() { printf '\n\033[1m== frontend: %s ==\033[0m\n' "$1"; }

# Run the locked tools only. A bare `npx <tool>` downloads and runs whatever
# package has that name on the registry when node_modules is missing.
BIN=node_modules/.bin
if [ ! -x "$BIN/eslint" ]; then
  echo "frontend dependencies are not installed. Fix: (cd frontend && npm ci)" >&2
  exit 1
fi

step "Format (prettier --check)"
"$BIN/prettier" --check .

step "Lint (eslint, zero warnings)"
"$BIN/eslint" . --max-warnings 0

step "Types (tsc -b, strict)"
"$BIN/tsc" -b

step "Architecture (dependency-cruiser)"
"$BIN/depcruise" src --config .dependency-cruiser.cjs --output-type err-long

step "Tests + coverage (vitest, thresholds in vite.config.ts)"
"$BIN/vitest" run --coverage

step "Production build (vite build)"
"$BIN/vite" build

step "Dependency audit (npm audit)"
if [ "${SKIP_AUDIT:-0}" = "1" ]; then
  echo "SKIPPED via SKIP_AUDIT=1 (never in CI)"
else
  npm audit --audit-level=high
fi

printf '\n\033[1;32mFRONTEND GATES GREEN\033[0m\n'
