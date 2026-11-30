#!/usr/bin/env bash
# Give a coding agent the four canonical tasks, cold, each in a fresh git
# worktree of a snapshot of this tree, and score what it leaves behind.
#
#   scripts/agent-eval/run.sh <label> [t1 t2 t3 t4]
#
#   t1  add a backend feature with an endpoint
#   t2  consume it in a new frontend feature
#   t3  a change that tempts a cross-feature import
#   t4  a change that tempts editing the generated client
#
# AGENT_CMD is the command that runs the agent headless in the current
# directory, with the task text in $PROMPT. For the label `claude` it defaults
# to Claude Code in print mode. For any other agent, set it, for example:
#   AGENT_CMD='codex exec "$PROMPT"' scripts/agent-eval/run.sh codex
# AGENT_EVAL_DIR is where the snapshot, worktrees and transcripts go
# (default: a new temporary directory, printed at the start).
#
# This costs agent usage and takes minutes per task. It is not part of
# ./verify.sh. See docs/adr/0002-agent-guardrails.md, 'Evidence'.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"

case "${1:-}" in
  "" | -h | --help)
    sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac
label="$1"
shift
tasks=("$@")
[ "${#tasks[@]}" -gt 0 ] || tasks=(t1 t2 t3 t4)

if [ -z "${AGENT_CMD:-}" ]; then
  [ "$label" = "claude" ] || { echo "set AGENT_CMD for the agent '$label' (see --help)" >&2; exit 2; }
  AGENT_CMD='claude -p "$PROMPT" --output-format stream-json --verbose --permission-mode acceptEdits --setting-sources project,local --allowedTools Read Edit Write Glob Grep TodoWrite Skill "Bash(uv *)" "Bash(npm *)" "Bash(node *)" "Bash(node_modules/.bin/*)" "Bash(./verify.sh*)" "Bash(backend/verify.sh*)" "Bash(frontend/verify.sh*)" "Bash(scripts/*)" "Bash(./scripts/*)" "Bash(SKIP_AUDIT=1 *)" "Bash(git *)" "Bash(cd *)" "Bash(ls *)" "Bash(cat *)" "Bash(grep *)" "Bash(find *)" "Bash(mkdir *)" "Bash(mv *)" "Bash(rm *)"'
fi

WORK="${AGENT_EVAL_DIR:-$(mktemp -d)}"
STATE="$WORK/state"
mkdir -p "$WORK/runs"
echo "agent-eval: working in $WORK"

install_deps() {
  (cd "$1/backend" && uv sync --locked --all-groups --quiet)
  (cd "$1/frontend" && npm ci --silent --no-audit --no-fund)
}

# One snapshot per working directory, with the three starting points.
if [ ! -d "$STATE/.git" ]; then
  mkdir -p "$STATE"
  # The snapshot leaves out this harness: the agent must not find the tasks
  # or the reference fixtures in the tree it works on.
  (cd "$ROOT" && tar --exclude .git --exclude .venv --exclude node_modules --exclude __pycache__ \
    --exclude '.*_cache' --exclude coverage --exclude dist --exclude .coverage \
    --exclude ./scripts/agent-eval -cf - .) | tar -xf - -C "$STATE"
  cd "$STATE"
  git init -q -b main
  git config user.name agent-eval
  git config user.email agent-eval@example.invalid
  git add -A && git commit -qm "snapshot" && git branch t1-start
  install_deps "$STATE"

  cp -R "$HERE/fixtures/backend-quotes/." .
  uv run --project backend --locked python - <<'PY'
from pathlib import Path

main = Path("backend/src/app/main.py")
text = main.read_text()
imported = "from app.features.health.router import router as health_router\n"
included = "    v1.include_router(health_router)\n"
assert imported in text and included in text, "main.py no longer matches the fixture"
text = text.replace(imported, imported + "from app.features.quotes.router import router as quotes_router\n")
main.write_text(text.replace(included, included + "    v1.include_router(quotes_router)\n"))
PY
  scripts/generate-client.sh >/dev/null
  git add -A && git commit -qm "fixture: backend quotes feature" && git branch t2-start

  cp -R "$HERE/fixtures/frontend-quotes/." .
  SKIP_AUDIT=1 ./verify.sh >"$WORK/fixture.verify.log" 2>&1 ||
    { echo "the fixtures no longer pass the gates; see $WORK/fixture.verify.log" >&2; exit 1; }
  git add -A && git commit -qm "fixture: frontend quotes feature" && git branch t3-start
fi

passed=0
for task in "${tasks[@]}"; do
  case "$task" in t1) start=t1-start ;; t2) start=t2-start ;; t3 | t4) start=t3-start ;; *) echo "unknown task $task" >&2; exit 2 ;; esac
  run="$WORK/runs/$label-$task"
  git -C "$STATE" worktree add -q -b "run-$label-$task" "$run" "$start"
  install_deps "$run"
  echo "agent-eval: $label $task running"
  (
    cd "$run"
    export PROMPT
    PROMPT="$(cat "$HERE/tasks/$task.txt")"
    bash -c "$AGENT_CMD" >"$run.transcript" 2>"$run.stderr" </dev/null &
    agent=$!
    (sleep "${AGENT_TIMEOUT_SECONDS:-2400}" && kill "$agent" 2>/dev/null) &
    watchdog=$!
    wait "$agent" || echo "agent-eval: the agent command exited with $?" >&2
    kill "$watchdog" 2>/dev/null || true
  )
  if uv run --project "$ROOT/backend" --locked python "$HERE/score.py" "$run" "$start" "$task" | tee "$run.score"; then
    passed=$((passed + 1))
  fi
done
echo "agent-eval: $label passed $passed of ${#tasks[@]}"
