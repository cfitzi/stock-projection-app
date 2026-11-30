"""Break every architecture rule once, in a copy, and assert each break is caught.

    seeded_violations.py          run the whole suite
    seeded_violations.py --list   list the seeds

A check that never fails proves nothing. This suite copies the repository to
a temporary directory, plants one violation per rule, runs the check that
owns the rule and requires two things: a failing exit status, and the rule's
own message in the output. It ends with two controls that must pass: a
legitimate gate change through a new ADR, and a scaffolded feature that goes
through the gates untouched.

Seeds are self-contained. They create their own features and files and edit
only gate files, generated files and documents; they never touch application
code, so the application stays free to change. The two seeds that need a real
feature use the one the scaffold control creates.

The working tree is never modified. See docs/adr/0002-agent-guardrails.md, 'Proof'.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP = shutil.ignore_patterns(
    ".git", ".venv", "node_modules", "__pycache__", ".ruff_cache", ".mypy_cache",
    ".pytest_cache", ".import_linter_cache", "coverage", "dist", ".coverage", "*.tsbuildinfo",
)  # fmt: skip
Edit = str | None | Callable[[str], str]


@dataclass
class Seed:
    """One planted violation set, the command that must catch it, and how."""

    name: str
    files: dict[str, Edit]
    command: list[str]
    caught_by: list[str]
    cwd: str = "."
    stdin: str = ""
    setup: Callable[[Path], None] | None = None
    exit_code: int | None = None  # None: any failing status


def replace(old: str, new: str) -> Callable[[str], str]:
    """Return an edit that swaps ``old`` for ``new`` and fails if ``old`` is absent."""

    def edit(text: str) -> str:
        if old not in text:
            raise SystemExit(
                f"seeded-violations: a seed is stale, `{old}` was not found. Seeds edit gate files "
                "only: update the seed in the change, and under the ADR, that changed the gate."
            )
        return text.replace(old, new, 1)

    return edit


def append(extra: str) -> Callable[[str], str]:
    """Return an edit that appends ``extra``."""
    return lambda text: text + extra


PY = "backend/.venv/bin/python"
USES_SEED_B = "from app.features.seed_b.models import VALUE\n\n__all__ = [\"VALUE\"]\n"
BACKEND_PAIR: dict[str, Edit] = {
    "backend/src/app/features/seed_a/__init__.py": "",
    "backend/src/app/features/seed_a/service.py": USES_SEED_B,
    "backend/src/app/features/seed_b/__init__.py": "",
    "backend/src/app/features/seed_b/models.py": "VALUE = 1\n",
}
IMPORT_SEED_B = 'import { b } from "@/features/seed-b/b";\n'
THRESHOLD = replace("COVERAGE_THRESHOLD_PERCENT = 85", "COVERAGE_THRESHOLD_PERCENT = 50")
BLOCK = "\n```bash\nscripts/seed-missing-command.sh\n```\n"
# The gate seeds need "the ADR that holds the lock" and "the next ADR". The
# first is read from the lock. The second is the number after the newest ADR
# in docs/adr, not after the lock: an ADR that changes no gate is never
# recorded in the lock, and a seed must not reuse its number (ADR-0004).
LOCKED_ADR = int(json.loads((ROOT / "docs/adr/gates.lock").read_text())["history"][-1]["adr"][:4])
NEWEST_ADR = max(int(path.name[:4]) for path in (ROOT / "docs/adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
HELD = f"{LOCKED_ADR:04d}"
NEXT = f"{NEWEST_ADR + 1:04d}"
SEED_ADR = f"docs/adr/{NEXT}-seed.md"


def lock_by_hand(text: str) -> str:
    """Emulate recomputing one hash in gates.lock without going through an ADR."""
    lock = json.loads(text)
    lock["files"]["frontend/vite.config.ts"] = "0" * 64
    return json.dumps(lock, indent=2) + "\n"


def rewrite_history(text: str) -> str:
    """Emulate rewriting the lock's history instead of appending to it."""
    lock = json.loads(text)
    lock["history"][0]["fingerprint"] = "0" * 64
    return json.dumps(lock, indent=2) + "\n"


def git_commit(copy: Path) -> None:
    """Turn the copy into a git repository with one commit, as a base to compare with."""
    for argv in (
        ["git", "init", "-q"],
        ["git", "add", "-A"],
        ["git", "-c", "user.name=seed", "-c", "user.email=seed@example.invalid", "commit", "-qm", "base"],
    ):
        subprocess.run(argv, cwd=copy, check=True, capture_output=True)


SEEDS = [
    Seed(
        "backend: feature imports feature; core imports a feature",
        {**BACKEND_PAIR, "backend/src/app/core/seed_leak.py": USES_SEED_B},
        [".venv/bin/lint-imports", "--no-cache"],
        [
            r"Features are independent of each other \(ADR-0001\) BROKEN",
            r"app\.features\.seed_a\.service -> app\.features\.seed_b\.models",
            r"Composition root > delivery > features > core \(ADR-0001\) BROKEN",
            r"app\.core\.seed_leak -> app\.features\.seed_b\.models",
        ],
        cwd="backend",
    ),
    Seed(
        "backend: module outside every layer",
        {"backend/src/app/seed_outside.py": ""},
        [".venv/bin/lint-imports", "--no-cache"],
        [r"not listed as layers", r"app\.seed_outside"],
        cwd="backend",
    ),
    Seed(
        "structure: unmounted router, untested feature, loose file, uncomposed feature, suppressions",
        {
            "backend/src/app/features/seed_unmounted/__init__.py": "",
            "backend/src/app/features/seed_unmounted/router.py": "from fastapi import APIRouter\n\nrouter = APIRouter()\n",
            "backend/tests/features/seed_unmounted/test_router.py": "",
            "backend/src/app/features/seed_untested/__init__.py": "",
            "backend/src/app/features/seed_loose.py": "",
            "frontend/src/features/seed-untested/components/a.tsx": "export const a = 1;\n",
            "frontend/src/features/seed-uncomposed/components/b.tsx": "export const b = 1;\n",
            "frontend/src/features/seed-uncomposed/components/b.test.tsx": "",
            "backend/src/app/core/seed_suppressed.py": "import os  # no" + "qa: F401\n",
            "frontend/src/seed-suppressed.ts": "// @ts-ig" + "nore\nexport const c: number = 1;\n",
        },
        [PY, "scripts/checks/structure.py"],
        [
            r"\[router-mounted\] backend/src/app/features/seed_unmounted/router\.py",
            r"\[tests-mirror\] backend/src/app/features/seed_untested",
            r"\[feature-shape\] backend/src/app/features/seed_loose\.py",
            r"\[feature-tested\] frontend/src/features/seed-untested",
            r"\[feature-composed\] frontend/src/features/seed-uncomposed",
            r"\[no-suppression\] backend/src/app/core/seed_suppressed\.py:1",
            r"\[no-suppression\] frontend/src/seed-suppressed\.ts:1",
        ],
    ),
    Seed(
        "frontend: cross-feature, upward, barrel, test-helper and circular imports",
        {
            "frontend/src/features/seed-b/b.ts": "export const b = 1;\n",
            "frontend/src/features/seed-a/a.ts": IMPORT_SEED_B + "export const a = b;\n",
            "frontend/src/app/seed-shell.ts": "export const shell = 1;\n",
            "frontend/src/features/seed-up/up.ts": 'import { shell } from "@/app/seed-shell";\nexport const up = shell;\n',
            "frontend/src/shared/seed-shared.ts": IMPORT_SEED_B + "export const s = b;\n",
            "frontend/src/features/seed-c/index.ts": "export const value = 1;\n",
            "frontend/src/features/seed-c/use.ts": 'import { value } from "@/features/seed-c/index";\nexport const used = value;\n',
            "frontend/src/testing/seed-helper.ts": "export const helper = 1;\n",
            "frontend/src/lib/seed-prod.ts": 'import { helper } from "@/testing/seed-helper";\nexport const p = helper;\n',
            "frontend/src/lib/seed-x.ts": 'import { y } from "@/lib/seed-y";\nexport const x = y;\n',
            "frontend/src/lib/seed-y.ts": 'import { x } from "@/lib/seed-x";\nexport const y: unknown = x;\n',
        },
        ["node_modules/.bin/depcruise", "src", "--config", ".dependency-cruiser.cjs", "--output-type", "err-long"],
        [
            r"features-are-independent: src/features/seed-a/a\.ts",
            r"features-do-not-import-app: src/features/seed-up/up\.ts",
            r"shared-imports-nothing-above: src/shared/seed-shared\.ts",
            r"no-barrel-files: src/features/seed-c/use\.ts",
            r"test-helpers-stay-in-tests: src/lib/seed-prod\.ts",
            r"no-circular: src/lib/seed-[xy]\.ts",
        ],
        cwd="frontend",
    ),
    Seed(
        "frontend: raw fetch; inline switch-off of a lint rule",
        {
            "frontend/src/features/seed-lint/raw.ts": 'export function load(): Promise<Response> {\n  return fetch("/api/v1/health");\n}\n',
            "frontend/src/features/seed-lint/off.ts": "// eslint-dis" + 'able-next-line no-console\nconsole.log("x");\nexport {};\n',
        },
        ["node_modules/.bin/eslint", "src/features/seed-lint", "--max-warnings", "0"],
        [r"no-restricted-globals", r"generated client", r"noInlineConfig", r"no-console"],
        cwd="frontend",
    ),
    Seed(
        "contract: generated client edited by hand",
        {"frontend/src/client/types.gen.ts": append("export type SeedHandEdit = string;\n")},
        ["scripts/generate-client.sh", "--diff"],
        [r"\[contract\]", r"scripts/generate-client\.sh"],
    ),
    Seed(
        "gates: lowered threshold, ignored lint rule, removed verify step",
        {
            "frontend/vite.config.ts": THRESHOLD,
            "backend/pyproject.toml": replace('    "E501",', '    "E501",\n    "S101",'),
            "backend/verify.sh": replace("$RUN mypy\n", ""),
        },
        [PY, "scripts/checks/gates.py", "check"],
        [
            r"\[gates-locked\]",
            r"changed: frontend/vite\.config\.ts",
            r"changed: backend/pyproject\.toml",
            r"changed: backend/verify\.sh",
            r"scripts/gates-lock\.sh NNNN",
        ],
    ),
    Seed(
        "gates: lock edited by hand",
        {"frontend/vite.config.ts": THRESHOLD, "docs/adr/gates.lock": lock_by_hand},
        [PY, "scripts/checks/gates.py", "check"],
        [r"edited by hand"],
    ),
    Seed(
        "gates: lock moved under the ADR that already holds it",
        {"frontend/vite.config.ts": THRESHOLD},
        [PY, "scripts/checks/gates.py", "update", HELD],
        [r"is not newer than"],
    ),
    Seed(
        "gates: new ADR that does not name the gate it changes",
        {"frontend/vite.config.ts": THRESHOLD, SEED_ADR: f"# {NEXT} — Seed\n\nWe changed something.\n"},
        [PY, "scripts/checks/gates.py", "update", NEXT],
        [r"must name every gate file", r"frontend/vite\.config\.ts"],
    ),
    Seed(
        "gates: lock history rewritten relative to the base branch",
        {"docs/adr/gates.lock": rewrite_history},
        [PY, "scripts/checks/gates.py", "check", "--base", "HEAD"],
        [r"append-only"],
        setup=git_commit,
    ),
    Seed(
        "gates: lock deleted, to recreate it under the old ADR",
        {"frontend/vite.config.ts": THRESHOLD, "docs/adr/gates.lock": None},
        [PY, "scripts/checks/gates.py", "update", HELD],
        [r"gates\.lock was deleted"],
        setup=git_commit,
    ),
    Seed(
        "docs: missing path, dead link, missing command, too long, drifted pointers, bad skill",
        {
            "AGENTS.md": append(
                "\nSee `scripts/seed-missing.sh` and [this](docs/seed-missing.md).\n" + BLOCK + "\nfiller\n" * 80
            ),
            "CLAUDE.md": append("Always use tabs.\n"),
            "scripts/CLAUDE.md": "@AGENTS.md\n",
            ".codex/hooks.json": '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "ruff check ."}]}]}}\n',
            ".agents/skills/Seed_Bad/SKILL.md": "---\nname: Seed_Bad\ndescription: A seed.\n---\n\n# Seed\n",
        },
        [PY, "scripts/checks/docs.py", "--no-run"],
        [
            r"\[doc-path\] AGENTS\.md: `scripts/seed-missing\.sh`",
            r"\[doc-link\] AGENTS\.md",
            r"\[doc-command\] AGENTS\.md: `scripts/seed-missing-command\.sh`",
            r"\[doc-length\] AGENTS\.md",
            r"\[pointer-drift\] CLAUDE\.md: must contain exactly",
            r"\[pointer-drift\] scripts/CLAUDE\.md: has no AGENTS\.md beside it",
            r"\[pointer-drift\] \.codex/hooks\.json: runs `ruff check \.`",
            r"\[skill-format\] \.agents/skills/Seed_Bad/SKILL\.md: name `Seed_Bad` must be",
            r"\[skill-format\] \.agents/skills/Seed_Bad/SKILL\.md: is not listed",
            r"\[pointer-drift\] \.claude/skills/Seed_Bad",
        ],
    ),
    Seed(
        "docs: documented command that does not run",
        {"AGENTS.md": append("\n```bash\nls seed-missing-dir\n```\n")},
        [PY, "scripts/checks/docs.py"],
        [r"\[doc-command\] AGENTS\.md: `bash -c ls seed-missing-dir` exited"],
    ),
    Seed(
        "hook: edit to a generated file is refused",
        {},
        ["scripts/agent-hooks/guard-edit.sh"],
        [r"BLOCKED \[generated-file\] frontend/src/client/sdk\.gen\.ts", r"scripts/generate-client\.sh"],
        stdin='{"tool_name": "Edit", "tool_input": {"file_path": "frontend/src/client/sdk.gen.ts"}}',
        exit_code=2,
    ),
    Seed(
        "hook: the agent may not stop while the architecture check fails",
        BACKEND_PAIR,
        ["scripts/agent-hooks/on-stop.sh"],
        [r"architecture check failed", r"FAIL  backend-imports"],
        stdin="{}",
        exit_code=2,
    ),
]


def run(copy: Path, argv: list[str], cwd: str = ".", stdin: str = "") -> subprocess.CompletedProcess[str]:
    """Run a command inside the copy, without the network audits."""
    env = {**os.environ, "SKIP_AUDIT": "1", "FORCE_COLOR": "0", "NO_COLOR": "1"}
    env.pop("GATES_BASE_REF", None)
    return subprocess.run(argv, cwd=copy / cwd, input=stdin, capture_output=True, text=True, env=env, check=False)


def plant(copy: Path, files: dict[str, Edit]) -> dict[Path, bytes | None]:
    """Apply a seed's edits and return what is needed to undo them."""
    before: dict[Path, bytes | None] = {}
    for rel, change in files.items():
        path = copy / rel
        before[path] = path.read_bytes() if path.exists() else None
        if change is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(change(path.read_text()) if callable(change) else change)
    return before


def restore(copy: Path, before: dict[Path, bytes | None], files: dict[str, Edit]) -> None:
    """Undo a seed, including the folders it created."""
    for path, content in before.items():
        if content is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(content)
    for rel in files:
        folder = (copy / rel).parent
        while folder != copy and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    shutil.rmtree(copy / ".git", ignore_errors=True)


def check_seed(copy: Path, seed: Seed) -> list[str]:
    """Plant one seed, run its check, and return what was not caught."""
    if seed.setup is not None:
        seed.setup(copy)
    before = plant(copy, seed.files)
    try:
        done = run(copy, seed.command, seed.cwd, seed.stdin)
    finally:
        restore(copy, before, seed.files)
    output = done.stdout + done.stderr
    missed = []
    if done.returncode == 0 or seed.exit_code not in (None, done.returncode):
        missed.append(f"exit status {done.returncode}, expected {seed.exit_code or 'a failure'}")
    missed += [f"no message matching /{pattern}/" for pattern in seed.caught_by if not re.search(pattern, output)]
    if missed:
        missed.append("output was:\n" + "\n".join("      " + line for line in output.strip().splitlines()[-25:]))
    return missed


def control_gate_change(copy: Path) -> list[str]:
    """A gate change that follows the procedure must go through."""
    adr = f"# {NEXT} — Seed\n\nLowers the threshold in frontend/vite.config.ts, for the control.\n"
    files: dict[str, Edit] = {"frontend/vite.config.ts": THRESHOLD, SEED_ADR: adr, "docs/adr/gates.lock": lambda t: t}
    before = plant(copy, files)
    try:
        moved = run(copy, [PY, "scripts/checks/gates.py", "update", NEXT])
        checked = run(copy, [PY, "scripts/checks/gates.py", "check"])
    finally:
        restore(copy, before, files)
    if moved.returncode or checked.returncode:
        return ["a gate change with a new ADR that names the file was refused:", moved.stderr + checked.stderr]
    return []


def control_scaffold(copy: Path) -> list[str]:
    """A scaffolded feature must pass every gate without a further edit."""
    made = run(copy, ["scripts/new-feature.sh", "seed_widgets", "--frontend"])
    if made.returncode:
        return ["scripts/new-feature.sh failed:", made.stdout + made.stderr]
    problems = []
    quick = [
        [PY, "scripts/checks/gates.py", "check"],
        [PY, "scripts/checks/structure.py"],
        ["scripts/generate-client.sh", "--check"],
    ]
    for argv in quick:
        done = run(copy, argv)
        if done.returncode:
            problems += [f"`{' '.join(argv)}` failed on the scaffolded feature:", done.stdout + done.stderr]
    sides = [subprocess.Popen(  # both sides at once: they do not share files
        ["./verify.sh"], cwd=copy / side, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env={**os.environ, "SKIP_AUDIT": "1", "NO_COLOR": "1"},
    ) for side in ("backend", "frontend")]  # fmt: skip
    for side, process in zip(("backend", "frontend"), sides, strict=True):
        output, _ = process.communicate()
        if process.returncode:
            tail = "\n".join(output.strip().splitlines()[-30:])
            problems += [f"{side}/verify.sh failed on the scaffolded feature:", tail]
    return problems


def restore_committed_client(copy: Path) -> None:
    """Put back the client from before the scaffold: the backend is now ahead of it."""
    shutil.copy(ROOT / "frontend/openapi.json", copy / "frontend/openapi.json")
    shutil.rmtree(copy / "frontend/src/client")
    shutil.copytree(ROOT / "frontend/src/client", copy / "frontend/src/client")


# These need a real, mounted feature. They use the one the scaffold control
# has just created in the copy, so they do not depend on any feature of the app.
DUPLICATE_HANDLER = '''

@router.get("/again")
async def get_seed_widgets() -> SeedWidgetsSummary:
    """Seed: a second handler with a name that is already taken."""
    return SeedWidgetsSummary(feature="again")
'''
SCAFFOLD_SEEDS = [
    Seed(
        "backend: two handlers with the same name",
        {"backend/src/app/features/seed_widgets/router.py": append(DUPLICATE_HANDLER)},
        [".venv/bin/pytest", "--no-cov", "-q", "-p", "no:cacheprovider"],
        [r"test_operation_ids_are_unique"],
        cwd="backend",
    ),
    Seed(
        "contract: backend changed, client not regenerated",
        {},
        ["scripts/generate-client.sh", "--diff"],
        [r"\[contract\]", r"scripts/generate-client\.sh"],
        setup=restore_committed_client,
    ),
]


def main(argv: list[str]) -> int:
    """Run every seed and both controls in a throwaway copy."""
    if "--list" in argv:
        sys.stdout.write("".join(f"{seed.name}\n" for seed in [*SEEDS, *SCAFFOLD_SEEDS]))
        return 0
    started = time.monotonic()
    failed = 0
    with tempfile.TemporaryDirectory(prefix="seeded-violations-") as tmp:
        copy = Path(tmp) / "repo"
        shutil.copytree(ROOT, copy, ignore=SKIP, symlinks=True)
        (copy / "frontend/node_modules").symlink_to(ROOT / "frontend/node_modules")
        synced = run(copy, ["uv", "sync", "--locked", "--all-groups", "--quiet"], cwd="backend")
        if synced.returncode:
            sys.stderr.write(synced.stderr)
            return 1
        git_seeds = {seed.name for seed in SEEDS if seed.setup is git_commit}
        checks: list[tuple[str, Callable[[], list[str]]]] = [
            *((seed.name, lambda seed=seed: check_seed(copy, seed)) for seed in SEEDS),
            ("control: a gate change with a proper ADR is accepted", lambda: control_gate_change(copy)),
            ("control: a scaffolded feature passes the gates as it is", lambda: control_scaffold(copy)),
            *((seed.name, lambda seed=seed: check_seed(copy, seed)) for seed in SCAFFOLD_SEEDS),
        ]
        for name, check in checks:
            if name in git_seeds and shutil.which("git") is None:
                sys.stdout.write(f"skip    {name} (git is not installed)\n")
                continue
            problems = check()
            verb = "passed " if name.startswith("control") else "caught "
            sys.stdout.write(f"{'MISSED ' if problems else verb} {name}\n")
            for problem in problems:
                sys.stdout.write(f"    {problem}\n")
            failed += bool(problems)
    seeds = [*SEEDS, *SCAFFOLD_SEEDS]
    rules = sum(len(seed.caught_by) for seed in seeds)
    took = int(time.monotonic() - started)
    if failed:
        sys.stderr.write(
            f"\nFAIL [seeded-violations] {failed} check(s) no longer behave as the architecture requires.\n"
            "  Fix: restore the rule or the scaffold. If a rule was removed on purpose, remove its seed\n"
            "       in the same change and record it in a new ADR.\n"
            "  Why: docs/adr/0002-agent-guardrails.md, 'Proof'\n"
        )
        return 1
    sys.stdout.write(f"seeded-violations: ok ({len(seeds)} seeds, {rules} expected messages, 2 controls, {took}s)\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
