#!/usr/bin/env bash
# Agent hook, when the agent is about to finish its turn: run the fast
# architecture check and send the agent back to work if it fails.
# Vendor hook configs only call this script; the rule lives here. Exits 2 with
# the findings on stderr to make the agent continue. With --json-decision it
# prints {"decision":"block","reason":...} and exits 0, for agents that expect
# that form.
# See docs/adr/0002-agent-guardrails.md, 'Hooks'.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

case "${1:-}" in
  -h | --help)
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

event="$(cat 2>/dev/null || true)"
# The agent is already continuing because of this hook: do not loop.
case "$event" in *'"stop_hook_active":true'* | *'"stop_hook_active": true'*) exit 0 ;; esac
# Nothing changed in a git checkout: nothing to check.
if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1 &&
  [ -z "$(git -C "$ROOT" status --porcelain 2>/dev/null)" ]; then
  exit 0
fi

report="$("$ROOT/scripts/check-fast.sh" 2>&1)" && exit 0

message="The architecture check failed. Fix these before finishing (each entry names the fix):
$report"
if [ "${1:-}" = "--json-decision" ]; then
  MESSAGE="$message" python3 -c 'import json, os; print(json.dumps({"decision": "block", "reason": os.environ["MESSAGE"]}))'
  exit 0
fi
echo "$message" >&2
exit 2
