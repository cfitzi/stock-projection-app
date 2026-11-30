#!/usr/bin/env bash
# Build the production image and check that one container really serves both
# the API and the frontend, under the same restrictions compose.yaml applies.
# CI runs exactly this script.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="app:smoke-test"
VERSION="smoke-$(date +%s)"
PORT="${SMOKE_PORT:-18000}"
BASE="http://127.0.0.1:$PORT"

docker build --build-arg "APP_VERSION=$VERSION" --tag "$IMAGE" "$ROOT"

container="$(docker run --detach --rm --read-only --cap-drop ALL \
  --security-opt no-new-privileges:true --publish "127.0.0.1:$PORT:8000" "$IMAGE")"
trap 'docker stop "$container" >/dev/null' EXIT

fail() {
  echo "SMOKE TEST FAILED: $1" >&2
  docker logs "$container" >&2 || true
  exit 1
}

for _ in $(seq 1 30); do
  if curl --silent --fail --output /dev/null "$BASE/api/v1/health"; then break; fi
  sleep 1
done

health="$(curl --silent --fail "$BASE/api/v1/health")" || fail "health endpoint did not answer"
[[ "$health" == *"\"version\":\"$VERSION\""* ]] || fail "health reported '$health', expected version $VERSION"

page="$(curl --silent --fail "$BASE/")" || fail "frontend entry document was not served"
[[ "$page" == *'<div id="root">'* ]] || fail "entry document has no #root element"

deep_link="$(curl --silent --fail "$BASE/some/client/route")" || fail "client-side route was not served"
[[ "$deep_link" == "$page" ]] || fail "client-side route did not fall back to the entry document"

asset="$(grep --only-matching --extended-regexp '/assets/[^"]+\.js' <<<"$page" | head -n 1)"
[[ -n "$asset" ]] || fail "entry document references no script under /assets/"
# GET, not HEAD: a response without a body is never compressed.
headers="$(curl --silent --fail --dump-header - --output /dev/null --header 'Accept-Encoding: gzip' "$BASE$asset")" || fail "$asset was not served"
grep --quiet --ignore-case 'cache-control: public, max-age=31536000, immutable' <<<"$headers" || fail "$asset is not cached immutably"
grep --quiet --ignore-case 'content-encoding: gzip' <<<"$headers" || fail "$asset is not compressed"

status="$(curl --silent --output /dev/null --write-out '%{http_code}' "$BASE/api/v1/unknown")"
[[ "$status" == "404" ]] || fail "unknown API path answered $status, expected 404"

user="$(docker exec "$container" id -u)"
[[ "$user" != "0" ]] || fail "container runs as root"

echo "IMAGE SMOKE TEST GREEN ($VERSION)"
