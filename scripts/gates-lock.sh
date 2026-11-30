#!/usr/bin/env bash
# The quality gates are locked to the ADR that last changed them
# (docs/adr/gates.lock). Changing a threshold, a lint or architecture rule, or
# a check script fails ./verify.sh until a new ADR records the change.
#
#   scripts/gates-lock.sh --check   verify the lock (./verify.sh runs this)
#   scripts/gates-lock.sh 0003      lock the current gates under docs/adr/0003-*.md
#
# The ADR must be new and must name every gate file it changes.
# See docs/adr/0002-agent-guardrails.md, 'Gates are locked'.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="uv run --project backend --locked python"

case "${1:-}" in
  -h | --help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' ;;
  --check) $PY scripts/checks/gates.py check ${GATES_BASE_REF:+--base "$GATES_BASE_REF"} ;;
  [0-9][0-9][0-9][0-9]*) $PY scripts/checks/gates.py update "$1" ;;
  *)
    echo "usage: $0 --check | <adr number, e.g. 0003>" >&2
    exit 2
    ;;
esac
