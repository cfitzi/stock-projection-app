#!/usr/bin/env bash
# Backend quality gates. The root verify.sh and CI run exactly this script.
#
# Never weaken a gate to pass it (thresholds live in pyproject.toml; changes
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

RUN="uv run --locked"

step() { printf '\n\033[1m== backend: %s ==\033[0m\n' "$1"; }

step "Format (ruff format --check)"
$RUN ruff format --check .

step "Lint (ruff)"
$RUN ruff check .

step "Types (mypy --strict)"
$RUN mypy

step "Architecture (import-linter)"
$RUN lint-imports

step "Complexity (xenon: absolute<=B, module/average<=A)"
$RUN xenon --max-absolute B --max-modules A --max-average A src

step "Tests + coverage (pytest, fail_under in pyproject)"
$RUN pytest

step "Dependency audit (pip-audit)"
if [ "${SKIP_AUDIT:-0}" = "1" ]; then
  echo "SKIPPED via SKIP_AUDIT=1 (never in CI)"
else
  # Audit the locked set, not whatever happens to be in the environment.
  uv export --locked --no-emit-project --format requirements-txt --quiet \
    | $RUN pip-audit --requirement /dev/stdin --disable-pip --require-hashes
fi

printf '\n\033[1;32mBACKEND GATES GREEN\033[0m\n'
