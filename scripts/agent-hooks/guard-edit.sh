#!/usr/bin/env bash
# Agent hook, before a file-editing tool call: refuse edits to generated files.
# Vendor hook configs (.claude/settings.json, .codex/hooks.json, ...) only call
# this script; the rule lives here. Reads the hook's JSON from stdin, exits 2
# with the reason on stderr to block, 0 to allow.
# See docs/adr/0002-agent-guardrails.md, 'Hooks'.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

case "${1:-}" in
  -h | --help)
    sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

command -v python3 >/dev/null 2>&1 || exit 0 # ./verify.sh still catches the edit

ROOT="$ROOT" python3 -c '
import json, os, re, sys

ROOT = os.environ["ROOT"]
PATH_KEYS = {"file_path", "filePath", "path", "notebook_path", "target_file", "absolute_path"}
READ_ONLY = re.compile(r"^(read|view|grep|glob|ls|list|search|cat)", re.I)
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)
GENERATED = (
    (re.compile(r"^frontend/src/client/"), "it is generated from the backend code",
     "change the backend route or schema, then run scripts/generate-client.sh",
     "docs/adr/0001-initial-architecture.md, API contract"),
    (re.compile(r"^frontend/openapi\.json$"), "it is generated from the backend code",
     "change the backend route or schema, then run scripts/generate-client.sh",
     "docs/adr/0001-initial-architecture.md, API contract"),
    (re.compile(r"^docs/adr/gates\.lock$"), "it is written by scripts/gates-lock.sh",
     "write a new ADR for the gate change, then run scripts/gates-lock.sh NNNN",
     "docs/adr/0002-agent-guardrails.md, Gates are locked"),
)

try:
    event = json.load(sys.stdin)
except ValueError:
    sys.exit(0)

paths, tools = [], []

def walk(node, key=""):
    if isinstance(node, dict):
        for k, v in node.items():
            walk(v, k)
    elif isinstance(node, list):
        for v in node:
            walk(v, key)
    elif isinstance(node, str):
        if key in ("tool_name", "toolName"):
            tools.append(node)
        elif key in PATH_KEYS:
            paths.append(node)
        elif node.lstrip().startswith("{"):
            try:
                walk(json.loads(node))  # some agents pass tool arguments as a JSON string
            except ValueError:
                pass
        paths.extend(PATCH_FILE.findall(node))

walk(event)
if tools and all(READ_ONLY.match(t) for t in tools):
    sys.exit(0)

for raw in paths:
    full = raw if os.path.isabs(raw) else os.path.join(event.get("cwd") or ROOT, raw)
    rel = os.path.relpath(os.path.realpath(full), os.path.realpath(ROOT)).replace(os.sep, "/")
    for pattern, reason, fix, why in GENERATED:
        if pattern.search(rel):
            sys.stderr.write(
                f"BLOCKED [generated-file] {rel}: {reason}; do not edit it by hand.\n"
                f"  Fix: {fix}.\n  Why: {why}\n"
            )
            sys.exit(2)
'
