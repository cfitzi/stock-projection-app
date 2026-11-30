"""Start the Databricks deploy tree the way the platform does, and check it serves.

Called by scripts/smoke-test-databricks-app.sh. It builds the deploy tree,
runs `uv sync` in it (what Databricks Apps run at deploy for a uv project),
then starts the command from app.yaml with the env from app.yaml and a port in
DATABRICKS_APP_PORT. It asserts what the image smoke test asserts: the API
answers with the built version, the frontend and its deep links are served,
hashed assets are cached and compressed, and an unknown API path is a 404.

This is an emulation. It proves the tree is complete and the command works;
it cannot prove what only the platform decides. See
docs/adr/0003-databricks-apps.md, 'Not verified'.
"""

import gzip
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
STARTUP_SECONDS = 60


def fail(reason: str, log: Path | None = None) -> None:
    """Stop with the reason and, when there is one, the end of the app's log."""
    sys.stderr.write(f"DATABRICKS SMOKE TEST FAILED: {reason}\n")
    if log is not None and log.exists():
        sys.stderr.write("".join(f"  | {line}\n" for line in log.read_text().splitlines()[-20:]))
    raise SystemExit(1)


def free_port() -> int:
    """Ask the operating system for a port nothing is listening on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def fetch(url: str, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    """GET a local URL and return status, lower-cased headers and the raw body."""
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as error:
        return error.code, {k.lower(): v for k, v in error.headers.items()}, error.read()


def platform_env(config: dict[str, object], port: int) -> dict[str, str]:
    """Build the environment the platform would give the app."""
    env = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "APP_VERSION", "APP_STATIC_DIR")}
    entries = config.get("env", [])
    if isinstance(entries, list):
        env.update({str(entry["name"]): str(entry["value"]) for entry in entries})
    env["DATABRICKS_APP_PORT"] = str(port)
    return env


def check(base: str, version: str, log: Path) -> None:
    """Assert the running app serves the API and the frontend correctly."""
    status, _, body = fetch(f"{base}/api/v1/health")
    if status != 200 or json.loads(body) != {"status": "ok", "version": version}:
        fail(f"health answered {status} {body!r}, expected version {version}", log)

    status, _, page = fetch(f"{base}/")
    if status != 200 or b'<div id="root">' not in page:
        fail("the frontend entry document was not served", log)

    status, _, deep_link = fetch(f"{base}/some/client/route")
    if status != 200 or deep_link != page:
        fail("a client-side route did not fall back to the entry document", log)

    asset = re.search(rb'/assets/[^"]+\.js', page)
    if asset is None:
        fail("the entry document references no script under /assets/", log)
        return
    status, headers, compressed = fetch(base + asset.group(0).decode(), {"Accept-Encoding": "gzip"})
    if status != 200 or headers.get("cache-control") != "public, max-age=31536000, immutable":
        fail(f"{asset.group(0).decode()} is not served with immutable caching", log)
    if headers.get("content-encoding") != "gzip" or not gzip.decompress(compressed):
        fail(f"{asset.group(0).decode()} is not compressed", log)

    status, _, _ = fetch(f"{base}/api/v1/unknown")
    if status != 404:
        fail(f"an unknown API path answered {status}, expected 404", log)


def main() -> int:
    """Build, install, start, check, stop."""
    with tempfile.TemporaryDirectory(prefix="databricks-app-") as tmp:
        tree, log = Path(tmp) / "app", Path(tmp) / "app.log"
        subprocess.run([str(ROOT / "scripts/databricks-app.sh"), "build", str(tree)], check=True)
        config = yaml.safe_load((tree / "app.yaml").read_text())
        port = free_port()
        env = platform_env(config, port)
        version = (tree / "VERSION").read_text().strip()

        # What the platform runs at deploy when pyproject.toml and uv.lock are present.
        subprocess.run(["uv", "sync", "--quiet"], cwd=tree, env=env, check=True)

        with log.open("w") as output:
            app = subprocess.Popen(config["command"], cwd=tree, env=env, stdout=output, stderr=subprocess.STDOUT)
            try:
                base = f"http://127.0.0.1:{port}"
                deadline = time.monotonic() + STARTUP_SECONDS
                while True:
                    if app.poll() is not None:
                        fail(f"the app exited with status {app.returncode} during startup", log)
                    try:
                        if fetch(f"{base}{config['health_check']['path']}")[0] == 200:
                            break
                    except OSError:
                        pass
                    if time.monotonic() > deadline:
                        fail(f"the health check did not pass within {STARTUP_SECONDS}s", log)
                    time.sleep(0.5)
                check(base, version, log)
            finally:
                app.terminate()
                app.wait(timeout=10)
    sys.stdout.write(f"DATABRICKS SMOKE TEST GREEN ({version})\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
