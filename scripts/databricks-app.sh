#!/usr/bin/env bash
# Build what Databricks Apps deploy: one directory with the backend, the built
# frontend and app.yaml. Databricks Apps run from source, not from an image,
# and see only one directory, so CI builds this tree and publishes it to a
# deploy branch that the app points at.
#
#   scripts/databricks-app.sh build <dir>   assemble the deploy tree in <dir>
#   scripts/databricks-app.sh publish       build it from a clean checkout and
#                                           push it as a commit on the deploy branch
#
# DEPLOY_BRANCH (default: databricks) and DEPLOY_REMOTE (default: origin)
# choose where publish pushes. See docs/adr/0003-databricks-apps.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

build() {
  local out="$1"
  if [ -e "$out" ] && [ -n "$(ls -A "$out")" ]; then
    echo "databricks-app: $out is not empty" >&2
    exit 1
  fi
  if [ ! -x frontend/node_modules/.bin/vite ]; then
    echo "frontend dependencies are not installed. Fix: (cd frontend && npm ci)" >&2
    exit 1
  fi
  mkdir -p "$out/scripts"
  out="$(cd "$out" && pwd)"

  # The frontend is built here, with the locked toolchain, so the platform
  # needs no Node.js and no build step.
  (cd frontend && node_modules/.bin/tsc -b && node_modules/.bin/vite build --outDir "$out/static" --emptyOutDir --logLevel warn)

  cp backend/app.yaml backend/pyproject.toml backend/uv.lock backend/.python-version "$out/"
  cp backend/scripts/serve_databricks.py "$out/scripts/"
  tar -C backend --exclude __pycache__ -cf - src | tar -C "$out" -xf -

  # Reported by /api/v1/health, so a running app says which commit it is.
  local version
  version="$(git rev-parse --short HEAD)"
  [ -z "$(git status --porcelain)" ] || version="$version-dirty"
  echo "$version" >"$out/VERSION"
  echo "databricks-app: built $version in $out"
}

publish() {
  local branch="${DEPLOY_BRANCH:-databricks}" remote="${DEPLOY_REMOTE:-origin}"
  if [ -n "$(git status --porcelain)" ]; then
    echo "databricks-app: commit your changes first; the deploy branch must match a commit" >&2
    exit 1
  fi
  local source work tree parent commit
  source="$(git rev-parse --short HEAD)"
  work="$(mktemp -d)"
  # Expanded now: the variable is local and gone by the time the trap runs.
  # shellcheck disable=SC2064
  trap "rm -rf '$work'" EXIT
  build "$work/app"

  # Write the tree and the commit directly, without touching this checkout:
  # the deploy branch shares no files with main.
  tree="$(GIT_INDEX_FILE="$work/index" GIT_WORK_TREE="$work/app" git add -A . &&
    GIT_INDEX_FILE="$work/index" git write-tree)"
  parent="$(git ls-remote --heads "$remote" "$branch" | cut -f1)"
  if [ -n "$parent" ]; then
    git fetch --quiet --no-tags "$remote" "$branch"
    commit="$(git commit-tree "$tree" -p "$parent" -m "Deploy $source")"
  else
    commit="$(git commit-tree "$tree" -m "Deploy $source")"
  fi
  git push --quiet "$remote" "$commit:refs/heads/$branch"
  echo "databricks-app: pushed $source to $branch on $remote as ${commit:0:7}"
}

case "${1:-}" in
  -h | --help | "") sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' ;;
  build)
    [ $# -eq 2 ] || { echo "usage: $0 build <dir>" >&2; exit 2; }
    build "$2"
    ;;
  publish) publish ;;
  *)
    echo "usage: $0 build <dir> | publish" >&2
    exit 2
    ;;
esac
