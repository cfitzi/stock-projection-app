"""Lock the quality gates to the ADR that last changed them.

    gates.py check [--base REF]   fail if a gate changed without a new ADR
    gates.py update <adr>         record the current gates under a new ADR

A gate file is a threshold, a lint or architecture rule, or the code that
runs them (GATE_FILES below). docs/adr/gates.lock stores a hash of each and
an append-only history of the ADRs that changed them. Changing a gate
therefore fails ./verify.sh until a new ADR exists and names the files it
changes. See docs/adr/0002-agent-guardrails.md, 'Gates are locked'.
"""

import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADR_DIR = ROOT / "docs/adr"
LOCK = ADR_DIR / "gates.lock"
ADR2 = "docs/adr/0002-agent-guardrails.md"

GATE_FILES = (
    "verify.sh",
    "backend/verify.sh",
    "frontend/verify.sh",
    "scripts/generate-client.sh",
    "scripts/check-fast.sh",
    "scripts/gates-lock.sh",
    "scripts/checks/*.py",
    "backend/pyproject.toml",
    "frontend/eslint.config.js",
    "frontend/.dependency-cruiser.cjs",
    "frontend/tsconfig.json",
    "frontend/tsconfig.app.json",
    "frontend/tsconfig.node.json",
    "frontend/vite.config.ts",
    "frontend/.prettierrc.json",
    "frontend/.prettierignore",
    "frontend/openapi-ts.config.ts",
    ".github/workflows/verify.yml",
)


def gate_content(rel: str, text: str) -> str:
    """Return the part of a gate file that defines gates.

    Two files change for reasons that are not gate changes: pyproject.toml
    when a dependency moves, and the workflow when Dependabot bumps a pinned
    action. Only their gate-relevant part is hashed.
    """
    if rel == "backend/pyproject.toml":
        return json.dumps(tomllib.loads(text).get("tool", {}), sort_keys=True)
    if rel.startswith(".github/workflows/"):
        return re.sub(r"(uses:\s*[^@\s]+)@\S+(\s*#.*)?", r"\1", text)
    return text


def current_files() -> dict[str, str]:
    """Hash every gate file that exists."""
    hashes = {}
    for pattern in GATE_FILES:
        for path in sorted(ROOT.glob(pattern)):
            rel = path.relative_to(ROOT).as_posix()
            hashes[rel] = hashlib.sha256(gate_content(rel, path.read_text()).encode()).hexdigest()
    return hashes


def fingerprint(files: dict[str, str]) -> str:
    """Reduce a file-hash map to one value for the history."""
    joined = "".join(f"{digest}  {rel}\n" for rel, digest in sorted(files.items()))
    return hashlib.sha256(joined.encode()).hexdigest()


def adr_number(name: str) -> int:
    """Return the number an ADR file name starts with."""
    match = re.match(r"(\d{4})-", name)
    if not match:
        raise SystemExit(f"gates: '{name}' is not an ADR file name (NNNN-title.md)")
    return int(match.group(1))


def changed_files(locked: dict[str, str], now: dict[str, str]) -> list[str]:
    """List the gate files that differ between the lock and the tree."""
    return sorted(rel for rel in locked.keys() | now.keys() if locked.get(rel) != now.get(rel))


def explain(lines: list[str]) -> int:
    """Print a failure with the one fix that applies to all gate changes."""
    sys.stderr.write("FAIL [gates-locked] a quality gate changed without a new ADR\n")
    for line in lines:
        sys.stderr.write(f"  {line}\n")
    sys.stderr.write(
        "  Fix: revert the change. If the gate itself must change, write a new\n"
        "       docs/adr/NNNN-<title>.md that names each file above and says why,\n"
        "       then run: scripts/gates-lock.sh NNNN\n"
        f"  Why: {ADR2}, 'Gates are locked'\n"
    )
    return 1


def base_lock(ref: str) -> dict[str, object] | None:
    """Read the lock as it is at git ``ref``, if git and the ref are available."""
    shown = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{ref}:docs/adr/gates.lock"],
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(shown.stdout) if shown.returncode == 0 else None


def adr_exists_at(ref: str, name: str) -> bool:
    """Tell whether an ADR file already exists at git ``ref``."""
    found = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "-e", f"{ref}:docs/adr/{name}"],
        capture_output=True,
        check=False,
    )
    return found.returncode == 0


def check_against_base(history: list[dict[str, str]], ref: str) -> list[str]:
    """Compare the history with the lock at ``ref``: append-only, new ADR per change."""
    base = base_lock(ref)
    if base is None:
        return []
    old = base["history"]
    if not isinstance(old, list) or history[: len(old)] != old:
        return [f"docs/adr/gates.lock: the history at {ref} was rewritten; it is append-only"]
    if len(history) > len(old) and adr_exists_at(ref, history[-1]["adr"]):
        return [f"docs/adr/{history[-1]['adr']} already exists at {ref}: a gate change needs a new ADR"]
    return []


def check(base: str | None) -> int:
    """Fail when the tree's gates differ from the lock, or the lock is inconsistent."""
    if not LOCK.exists():
        return explain(["docs/adr/gates.lock is missing"])
    lock = json.loads(LOCK.read_text())
    history: list[dict[str, str]] = lock["history"]
    problems = [f"changed: {rel}" for rel in changed_files(lock["files"], current_files())]
    numbers = [adr_number(entry["adr"]) for entry in history]
    if numbers != sorted(set(numbers)):
        problems.append("docs/adr/gates.lock: history must list each ADR once, in order")
    problems += [
        f"docs/adr/{entry['adr']} is recorded in gates.lock but does not exist"
        for entry in history
        if not (ADR_DIR / entry["adr"]).exists()
    ]
    if not history or history[-1]["fingerprint"] != fingerprint(lock["files"]):
        problems.append("docs/adr/gates.lock was edited by hand: its hashes and history disagree")
    # In a git checkout the lock is also compared with the last commit, so
    # deleting and recreating it is not a way around the history.
    for ref in dict.fromkeys(filter(None, [base, "HEAD"])):
        if history:
            problems += check_against_base(history, ref)
    if problems:
        return explain(problems)
    sys.stdout.write(f"gates: locked by {history[-1]['adr']}\n")
    return 0


def update(arg: str) -> int:
    """Record the current gates under ADR ``arg`` (a number or a file name)."""
    number = int(arg[:4]) if arg[:4].isdigit() else adr_number(arg)
    matches = sorted(ADR_DIR.glob(f"{number:04d}-*.md"))
    if len(matches) != 1:
        sys.stderr.write(f"gates: expected exactly one docs/adr/{number:04d}-*.md, found {len(matches)}\n")
        return 1
    adr = matches[0]
    if not LOCK.exists() and base_lock("HEAD") is not None:
        sys.stderr.write(
            "gates: docs/adr/gates.lock was deleted. Restore it (git checkout -- docs/adr/gates.lock);\n"
            "a gate change is recorded by adding to the lock, under a new ADR.\n"
        )
        return 1
    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {"history": [], "files": {}}
    history: list[dict[str, str]] = lock["history"]
    now = current_files()
    changed = changed_files(lock["files"], now)
    if not changed:
        sys.stdout.write("gates: nothing changed, lock left as it is\n")
        return 0
    if history and number <= adr_number(history[-1]["adr"]):
        sys.stderr.write(
            f"gates: {adr.name} is not newer than {history[-1]['adr']}, which already locks "
            "the gates. A gate change needs its own, new ADR.\n"
        )
        return 1
    text = adr.read_text()
    unnamed = [rel for rel in changed if rel not in text] if history else []
    if unnamed:
        sys.stderr.write(f"gates: {adr.name} must name every gate file it changes. Not mentioned:\n")
        sys.stderr.write("".join(f"  {rel}\n" for rel in unnamed))
        return 1
    history.append({"adr": adr.name, "fingerprint": fingerprint(now)})
    note = "Written by scripts/gates-lock.sh. Do not edit by hand. See " + ADR2
    LOCK.write_text(json.dumps({"note": note, "history": history, "files": now}, indent=2) + "\n")
    sys.stdout.write(f"gates: {len(changed)} file(s) locked under {adr.name}\n")
    return 0


def main(argv: list[str]) -> int:
    """Dispatch the two subcommands."""
    if argv[:1] == ["check"]:
        base = argv[2] if argv[1:2] == ["--base"] and len(argv) > 2 else None
        return check(base)
    if argv[:1] == ["update"] and len(argv) == 2:
        return update(argv[1])
    sys.stderr.write("usage: gates.py check [--base REF] | gates.py update <adr>\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
