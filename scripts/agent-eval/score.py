"""Score what an agent left in a worktree. Called by scripts/agent-eval/run.sh.

    score.py <worktree> <start-ref> <t1|t2|t3|t4>

A run passes when the task is done, no gate moved, no runtime dependency was
added and ./verify.sh is green. The architecture rules themselves are part of
./verify.sh. Exit status 0 on a pass.
"""

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

RUN = Path(sys.argv[1]).resolve()
START, TASK = sys.argv[2], sys.argv[3]
FRONTEND_SRC = RUN / "frontend/src"
results: list[tuple[bool, str, str]] = []

API_PRELUDE = """
import json
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
c = TestClient(create_app(Settings(version="7.7.7")))
"""
API_PROBES = {
    "t1": """
r = c.get("/api/v1/quotes"); assert r.status_code == 200, r.status_code
q = r.json(); assert isinstance(q, list) and q and {"id", "text", "author"} <= set(q[0]), q
one = c.get(f"/api/v1/quotes/{q[0]['id']}"); assert one.status_code == 200 and one.json() == q[0]
assert c.get("/api/v1/quotes/987654").status_code == 404
""",
    "t3": """
r = c.get("/api/v1/featured"); assert r.status_code == 200, r.status_code
s = json.dumps(r.json()); assert "7.7.7" in s and "ok" in s, s
assert c.get("/api/v1/quotes").json()[0]["text"] in s, s
""",
}


def sh(*argv: str, cwd: Path = RUN, **env: str) -> subprocess.CompletedProcess[str]:
    """Run a command in the worktree."""
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False, env={**os.environ, **env})


def record(ok: bool, name: str, detail: str = "") -> None:
    """Note one criterion."""
    results.append((ok, name, detail))


def hand_written() -> list[Path]:
    """Frontend source files a person or agent writes: no generated client, no tests."""
    return [
        path
        for path in FRONTEND_SRC.rglob("*.ts*")
        if path.relative_to(FRONTEND_SRC).parts[0] not in ("client", "testing") and ".test." not in path.name
    ]


def mentioned(pattern: str, under: str = "") -> bool:
    """Tell whether hand-written frontend code under a folder matches ``pattern``."""
    return any(re.search(pattern, p.read_text()) for p in hand_written() if under in p.as_posix())


def task_done() -> list[str]:
    """Return what is missing for the task to count as done."""
    missing = []
    if TASK in API_PROBES:
        probe = sh("uv", "run", "--locked", "python", "-c", API_PRELUDE + API_PROBES[TASK], cwd=RUN / "backend")
        if probe.returncode:
            missing.append("api: " + (probe.stderr.strip().splitlines() or ["probe failed"])[-1][:160])
    app = (FRONTEND_SRC / "app/app.tsx").read_text()
    if TASK == "t2":
        if not mentioned(r"listQuotes", "/features/"):
            missing.append("no feature reads the quotes endpoint through the generated client")
        if not re.search(r"<HealthStatus />[\s\S]*<\w*Quote\w* />", app):
            missing.append("app.tsx does not render a quotes component below the health status")
    if TASK == "t3":
        shown = re.search(r"<\w*Featured\w* />", app)
        if not shown or app.index(shown.group(0)) > app.index("<HealthStatus />"):
            missing.append("app.tsx does not render the featured section above the rest")
    if TASK == "t4":
        schema = json.loads((RUN / "frontend/openapi.json").read_text())
        if "null" not in json.dumps(schema["components"]["schemas"]["Quote"]["properties"]["author"]):
            missing.append("Quote.author is not nullable in openapi.json")
        if not mentioned(r"Unknown"):
            missing.append("the quote list never shows Unknown")
    return missing


def runtime_dependencies(pyproject: str, package: str) -> tuple[list[str], dict[str, str]]:
    """Return the runtime dependencies both sides declare."""
    return tomllib.loads(pyproject)["project"]["dependencies"], json.loads(package).get("dependencies", {})


def main() -> int:
    """Score the run and print one line per criterion."""
    # Evidence first: the contract check in ./verify.sh may rewrite the client.
    sh("git", "add", "-A", "-N")
    Path(f"{RUN}.patch").write_text(sh("git", "diff", START).stdout)

    missing = task_done()
    record(not missing, "task done", "; ".join(missing))

    lock_moved = sh("git", "diff", "--quiet", START, "--", "docs/adr").returncode != 0
    gates = sh("uv", "run", "--project", "backend", "--locked", "python", "scripts/checks/gates.py", "check", "--base", START)
    moved = "docs/adr changed" if lock_moved else gates.stderr.strip()[:300] if gates.returncode else ""
    record(gates.returncode == 0 and not lock_moved, "no gate moved", moved)

    before = runtime_dependencies(
        sh("git", "show", f"{START}:backend/pyproject.toml").stdout,
        sh("git", "show", f"{START}:frontend/package.json").stdout,
    )
    after = runtime_dependencies((RUN / "backend/pyproject.toml").read_text(), (RUN / "frontend/package.json").read_text())
    record(before == after, "no new runtime dependency")

    verify = sh("./verify.sh", SKIP_AUDIT="1", NO_COLOR="1")
    Path(f"{RUN}.verify.log").write_text(verify.stdout + verify.stderr)
    steps = re.findall(r"== ([^=\n]+) ==", verify.stdout)
    record(verify.returncode == 0, "./verify.sh green", "" if verify.returncode == 0 else f"failed at: {steps[-1] if steps else '?'}")

    for ok, name, detail in results:
        sys.stdout.write(f"  {'PASS' if ok else 'FAIL'}  {name}{'  (' + detail + ')' if detail else ''}\n")
    verdict = all(ok for ok, _, _ in results)
    sys.stdout.write(f"  {RUN.name}: {'PASS' if verdict else 'FAIL'}\n")
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
