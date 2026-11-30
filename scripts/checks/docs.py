"""Tests for the agent-facing documents, the vendor pointers and the skills.

    docs.py            every check, including running the documented commands
    docs.py --no-run   everything except running commands

Documents: the root AGENTS.md, any AGENTS.md in a subfolder, and
.agents/skills/*/SKILL.md. Only the root file is required.

  doc-length     root AGENTS.md under 150 lines, nested under 60, a skill at most 500
  doc-link       every relative Markdown link resolves
  doc-path       every path in inline code exists
  doc-command    every command exists, and every line of a ```bash block runs:
                 a repository script is run with --help (scripts/check-fast.sh
                 is run for real); any other line is run as written, so bash
                 blocks must hold read-only commands. A line with a
                 <placeholder> is only checked for its executable.
  pointer-drift  vendor files are pointers and nothing more; hook configs call
                 only scripts/agent-hooks/
  skill-format   skills follow the Agent Skills specification and are indexed

See docs/adr/0002-agent-guardrails.md, 'One source of truth for agent instructions'.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADR2 = "docs/adr/0002-agent-guardrails.md"
SKILLS = ROOT / ".agents/skills"

ROOT_DOC = ROOT / "AGENTS.md"
PRUNED = {"node_modules", ".venv", ".git", "dist", "coverage", "fixtures"}
LIMITS = {"root": 149, "nested": 59, "skill": 500}

# Shared folders the architecture creates when a second feature needs them
# (ADR-0001). Documents may name them before they exist.
CREATED_ON_DEMAND = {
    "frontend/src/components",
    "frontend/src/hooks",
    "frontend/src/lib",
    "src/components",
    "src/hooks",
    "src/lib",
}
RUN_FOR_REAL = {"scripts/check-fast.sh"}
HOOK_CONFIGS = (
    ".claude/settings.json",
    ".codex/hooks.json",
    ".gemini/settings.json",
    ".github/hooks/guardrails.json",
)
HOOK_COMMAND = re.compile(
    r'^"?(\$CLAUDE_PROJECT_DIR"?/|\$\(git rev-parse --show-toplevel\)/|\$GEMINI_PROJECT_DIR/|\./)'
    r'scripts/agent-hooks/(guard-edit|on-stop)\.sh"?( --json-decision)?$'
)
SKILL_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}

failures: list[str] = []


def fail(rule: str, where: Path | str, problem: str, fix: str) -> None:
    """Record one violation in the format every guardrail check uses."""
    location = where.relative_to(ROOT) if isinstance(where, Path) else where
    failures.append(f"FAIL [{rule}] {location}: {problem}\n  Fix: {fix}\n  Why: {ADR2}")


def skill_docs() -> list[Path]:
    """Return every SKILL.md in the canonical skills directory."""
    return sorted(SKILLS.glob("*/SKILL.md"))


def named(filename: str) -> list[Path]:
    """Return every file called ``filename`` below the root, outside vendored folders."""
    found = []
    for folder, subfolders, files in os.walk(ROOT):
        subfolders[:] = [d for d in subfolders if d not in PRUNED]
        if filename in files and Path(folder) != ROOT:
            found.append(Path(folder) / filename)
    return sorted(found)


def base_dirs(doc: Path) -> list[Path]:
    """Directories a path in ``doc`` may be relative to: its folder, then the root."""
    if doc.name == "SKILL.md":
        return [ROOT, doc.parent]
    return [doc.parent, ROOT]


def resolves(doc: Path, target: str) -> bool:
    """Tell whether ``target`` names something that exists, as seen from ``doc``."""
    if target.startswith("@/"):
        stem = ROOT / "frontend/src" / target[2:]
        return any(Path(f"{stem}{suffix}").exists() for suffix in ("", ".ts", ".tsx"))
    clean = target.rstrip("/")
    if clean in CREATED_ON_DEMAND:
        return True
    return any((base / clean).exists() for base in base_dirs(doc))


def check_length(doc: Path, kind: str) -> None:
    """Keep documents short enough to be read in full."""
    count = len(doc.read_text().splitlines())
    if count > LIMITS[kind]:
        fail(
            "doc-length",
            doc,
            f"{count} lines, the limit is {LIMITS[kind]}",
            "cut it, or link to the README or an ADR instead of restating them.",
        )


def strip_fences(text: str) -> str:
    """Remove fenced code blocks, which are checked as commands instead."""
    return re.sub(r"^\s*```.*?^\s*```", "", text, flags=re.S | re.M)


def check_links_and_paths(doc: Path) -> None:
    """Every relative link and every path in inline code must exist."""
    prose = strip_fences(doc.read_text())
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if re.match(r"[a-z]+://|#|mailto:", target):
            continue
        if not resolves(doc, target.split("#")[0]):
            fail("doc-link", doc, f"link target `{target}` does not exist", "fix or remove the link.")
    for span in re.findall(r"`([^`\n]+)`", prose):
        if " " in span:
            check_executable(doc, span)
        elif "/" in span and not re.search(r"[<>*…|]|^https?:|^/", span) and not resolves(doc, span):
            fail("doc-path", doc, f"`{span}` does not exist", "fix the path or remove the mention.")


def split_command(line: str) -> list[str]:
    """Return the words of a command line without leading VAR=value assignments."""
    words = line.split()
    while words and re.fullmatch(r"[A-Z_][A-Z0-9_]*=\S*", words[0]):
        words.pop(0)
    return words


def script_path(doc: Path, word: str) -> Path | None:
    """Return the repository script ``word`` names, if it names one."""
    if not word.endswith(".sh"):
        return None
    for base in base_dirs(doc):
        candidate = (base / word).resolve()
        if candidate.is_file():
            return candidate
    return ROOT / word  # reported as missing by the caller


def check_executable(doc: Path, line: str) -> bool:
    """Check that the program a command line starts with exists."""
    words = split_command(line)
    if not words:
        return True
    first = words[0]
    script = script_path(doc, first)
    if script is not None:
        if not (script.is_file() and os.access(script, os.X_OK)):
            fail("doc-command", doc, f"`{line}`: {first} is missing or not executable", "fix the command.")
            return False
        return True
    if first == "uv" and words[1:3] == ["run", "--locked"] and len(words) > 3:
        if not (ROOT / "backend/.venv/bin" / words[3]).exists():
            fail("doc-command", doc, f"`{line}`: backend has no tool `{words[3]}`", "fix the command.")
            return False
        return True
    if "/" in first:
        if not any((base / first).exists() for base in base_dirs(doc)):
            fail("doc-command", doc, f"`{line}`: `{first}` does not exist", "fix the command.")
            return False
        return True
    return True  # prose in backticks, or a shell builtin


def check_commands(doc: Path, run: bool, seen: set[tuple[str, str]]) -> None:
    """Every line of every bash block must exist and, with ``run``, exit 0."""
    cwd = ROOT if doc.name == "SKILL.md" else doc.parent
    for block in re.findall(r"^\s*```bash\n(.*?)^\s*```", doc.read_text(), flags=re.S | re.M):
        for raw in block.splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or not check_executable(doc, line):
                continue
            words = split_command(line)
            script = script_path(doc, words[0])
            if script is not None:
                rel = script.relative_to(ROOT).as_posix()
                real = rel in RUN_FOR_REAL and "<" not in line
                argv = [str(script)] if real else [str(script), "--help"]
            elif "<" in line:
                continue
            else:
                argv = ["bash", "-c", line]
            key = (str(cwd), " ".join(argv))
            if not run or key in seen:
                continue
            seen.add(key)
            done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=300, check=False)
            if done.returncode != 0:
                tail = (done.stdout + done.stderr).strip().splitlines()[-6:]
                fail(
                    "doc-command",
                    doc,
                    f"`{' '.join(argv).replace(str(ROOT) + '/', '')}` exited {done.returncode}: " + " / ".join(tail),
                    "make the documented command work, or correct the document.",
                )


def check_pointers() -> None:
    """Vendor files point at the canonical documents and add nothing."""
    pointer = "restore the pointer; put the content in AGENTS.md or a skill."
    documents = {ROOT_DOC, *named("AGENTS.md")}
    for claude in sorted({doc.with_name("CLAUDE.md") for doc in documents} | {ROOT / "CLAUDE.md", *named("CLAUDE.md")}):
        if claude.with_name("AGENTS.md") not in documents:
            fail("pointer-drift", claude, "has no AGENTS.md beside it to point at", "delete it, or write the AGENTS.md.")
        elif not claude.is_file() or claude.read_text() != "@AGENTS.md\n":
            fail("pointer-drift", claude, "must contain exactly `@AGENTS.md`", pointer)
    aider = ROOT / ".aider.conf.yml"
    lines = [x for x in aider.read_text().splitlines() if x.strip() and not x.startswith("#")] if aider.is_file() else []
    if lines != ["read: AGENTS.md"]:
        fail("pointer-drift", aider, "must contain only `read: AGENTS.md`", pointer)

    canonical = {p.parent.name for p in skill_docs()}
    linked = ROOT / ".claude/skills"
    present = {p.name for p in linked.iterdir()} if linked.is_dir() else set()
    for name in sorted(canonical | present):
        entry = linked / name
        if name not in canonical or not entry.is_symlink() or entry.resolve() != (SKILLS / name).resolve():
            fail(
                "pointer-drift",
                entry,
                "must be a symlink to the skill of the same name in .agents/skills/",
                f"ln -s ../../.agents/skills/{name} .claude/skills/{name} (or delete the stray entry).",
            )

    for rel in HOOK_CONFIGS:
        path = ROOT / rel
        try:
            config = json.loads(path.read_text())
        except (OSError, ValueError):
            fail("pointer-drift", rel, "missing or not valid JSON", "restore the hook configuration.")
            continue
        commands = list(hook_commands(config))
        if not commands:
            fail("pointer-drift", rel, "defines no hook command", "restore the hook configuration.")
        for command in commands:
            if not HOOK_COMMAND.match(command):
                fail(
                    "pointer-drift",
                    rel,
                    f"runs `{command}`",
                    "a hook may only call scripts/agent-hooks/guard-edit.sh or on-stop.sh; put logic there.",
                )
    gemini = ROOT / ".gemini/settings.json"
    if gemini.is_file() and json.loads(gemini.read_text()).get("context", {}).get("fileName") != ["AGENTS.md"]:
        fail("pointer-drift", gemini, 'context.fileName must be ["AGENTS.md"]', pointer)
    for script in ("guard-edit.sh", "on-stop.sh"):
        if not os.access(ROOT / "scripts/agent-hooks" / script, os.X_OK):
            fail("pointer-drift", f"scripts/agent-hooks/{script}", "missing or not executable", "restore it.")


def hook_commands(node: object) -> list[str]:
    """Collect every command string in a hook configuration."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("command", "bash", "powershell") and isinstance(value, str):
                found.append(value)
            else:
                found += hook_commands(value)
    elif isinstance(node, list):
        for value in node:
            found += hook_commands(value)
    return found


def frontmatter(doc: Path) -> dict[str, str] | None:
    """Parse the flat YAML frontmatter of a SKILL.md."""
    match = re.match(r"---\n(.*?)\n---\n", doc.read_text(), flags=re.S)
    if not match:
        return None
    fields = {}
    for line in match.group(1).splitlines():
        if line.strip() and not line.startswith((" ", "#")):
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip().strip("\"'")
    return fields


def check_skills() -> None:
    """Apply the Agent Skills specification's rules for SKILL.md."""
    index = ROOT_DOC.read_text()
    fix = "see https://agentskills.io/specification."
    for entry in sorted(p for p in SKILLS.iterdir() if p.is_dir()) if SKILLS.is_dir() else []:
        doc = entry / "SKILL.md"
        if not doc.is_file():
            fail("skill-format", entry, "has no SKILL.md", fix)
            continue
        fields = frontmatter(doc)
        if fields is None:
            fail("skill-format", doc, "has no YAML frontmatter", fix)
            continue
        name, description = fields.get("name", ""), fields.get("description", "")
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
            fail("skill-format", doc, f"name `{name}` must be 1-64 lowercase letters, digits and single hyphens", fix)
        if name != entry.name:
            fail("skill-format", doc, f"name `{name}` must match its directory `{entry.name}`", fix)
        if not 1 <= len(description) <= 1024:
            fail("skill-format", doc, f"description must be 1-1024 characters, it has {len(description)}", fix)
        if set(fields) - SKILL_KEYS:
            fail("skill-format", doc, f"unknown frontmatter keys {sorted(set(fields) - SKILL_KEYS)}", fix)
        if f"`{entry.name}`" not in index:
            fail("skill-format", doc, "is not listed in the root AGENTS.md", "add it to the Skills section there.")


def main(argv: list[str]) -> int:
    """Run every check and report."""
    run = "--no-run" not in argv
    if run and shutil.which("uv") is None:
        sys.stderr.write("docs: uv is required to run the documented commands\n")
        return 1
    docs = [(ROOT_DOC, "root"), *((d, "nested") for d in named("AGENTS.md")), *((d, "skill") for d in skill_docs())]
    seen: set[tuple[str, str]] = set()
    for doc, kind in docs:
        if not doc.is_file():
            fail("doc-path", doc, "is missing", "restore it.")
            continue
        check_length(doc, kind)
        check_links_and_paths(doc)
        check_commands(doc, run, seen)
    check_pointers()
    check_skills()
    if failures:
        sys.stderr.write("\n".join(failures) + "\n")
        sys.stderr.write(f"\ndocs: {len(failures)} problem(s)\n")
        return 1
    ran = f", {len(seen)} command(s) run" if run else ""
    sys.stdout.write(f"docs: ok ({len(docs)} documents{ran})\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
