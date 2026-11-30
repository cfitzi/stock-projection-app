#!/usr/bin/env bash
# The architecture rules in a few seconds: run it after every edit.
# ./verify.sh is still the definition of done; this is the early warning.
#
#   gates             no gate changed without an ADR
#   structure         features are shaped, mounted, tested and composed;
#                     no inline switch-off of a rule
#   backend imports   layers and feature independence (import-linter)
#   frontend imports  direction, feature independence, no barrels (dependency-cruiser)
#   contract          the generated client matches the backend (nothing is rewritten)
#
# Every failure prints the fix and the ADR behind the rule.
set -uo pipefail
cd "$(dirname "$0")/.."

case "${1:-}" in
  -h | --help)
    sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

if [ ! -x frontend/node_modules/.bin/depcruise ]; then
  echo "frontend dependencies are not installed. Fix: (cd frontend && npm ci)" >&2
  exit 1
fi

out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
start=$SECONDS
PY="uv run --project backend --locked python"

# The checks are independent, so they run side by side.
run() {
  local name="$1"
  shift
  ("$@" >"$out/$name.log" 2>&1; echo $? >"$out/$name.rc") &
}
run gates $PY scripts/checks/gates.py check
run structure $PY scripts/checks/structure.py
run backend-imports bash -c 'cd backend && uv run --locked lint-imports'
run frontend-imports bash -c 'cd frontend && node_modules/.bin/depcruise src --config .dependency-cruiser.cjs --output-type err-long'
run contract scripts/generate-client.sh --diff
wait

hint() {
  case "$1" in
    backend-imports)
      echo "  Fix: a feature imports only itself and app.core. Move what two features need into"
      echo "       backend/src/app/core/, or compose them in backend/src/app/main.py."
      echo "  Why: docs/adr/0001-initial-architecture.md, 'Backend structure'"
      ;;
    frontend-imports)
      echo "  Fix: see the rule comment above. Shared code goes down (src/components, src/hooks,"
      echo "       src/lib); features meet only in src/app."
      echo "  Why: docs/adr/0001-initial-architecture.md, 'Frontend structure'"
      ;;
  esac
}

failed=0
for name in gates structure backend-imports frontend-imports contract; do
  if [ "$(cat "$out/$name.rc")" = "0" ]; then
    echo "ok    $name"
  else
    failed=1
    echo "FAIL  $name"
    sed 's/^/  | /' "$out/$name.log"
    hint "$name"
  fi
done

if [ "$failed" = "1" ]; then
  echo "check-fast: FAILED ($((SECONDS - start))s)" >&2
  exit 1
fi
echo "check-fast: ok ($((SECONDS - start))s)"
