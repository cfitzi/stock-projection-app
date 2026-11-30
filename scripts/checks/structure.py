"""Structure rules that the import linters cannot express.

Run through scripts/check-fast.sh or ./verify.sh. Each failure names the fix
and the ADR that explains the rule. Exit status is 1 when any rule fails.

Rules:
  feature-shape        a feature is a package (backend) or folder (frontend), nothing else
  router-mounted       a backend feature's router is included in app/main.py
  tests-mirror         a backend feature has tests under tests/features/<name>/
  feature-tested       a frontend feature has at least one test beside its code
  feature-composed     a frontend feature is imported by the app shell
  no-suppression       no inline switch-off of a lint, type or coverage rule
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADR1 = "docs/adr/0001-initial-architecture.md"
ADR2 = "docs/adr/0002-agent-guardrails.md"

BACKEND_FEATURES = ROOT / "backend/src/app/features"
BACKEND_TESTS = ROOT / "backend/tests/features"
BACKEND_MAIN = ROOT / "backend/src/app/main.py"
FRONTEND_SRC = ROOT / "frontend/src"
FRONTEND_FEATURES = FRONTEND_SRC / "features"

IGNORED_DIRS = {"__pycache__", "node_modules", ".venv", "dist", "coverage"}

# Markers that switch a gate off for one line or one file. Built from pieces so
# this file does not match its own patterns.
SUPPRESSIONS = re.compile(
    "|".join(
        [
            r"#\s*no" + r"qa\b",
            r"#\s*type:\s*ig" + r"nore",
            r"#\s*pragma:\s*no\s*co" + r"ver",
            r"#\s*no" + r"sec\b",
            r"eslint-dis" + r"able",
            r"@ts-ig" + r"nore",
            r"@ts-expect-er" + r"ror",
            r"@ts-no" + r"check",
            r"(v8|istanbul|c8)\s+ig" + r"nore",
        ]
    )
)
# (file, marker) pairs an ADR has accepted. Adding one changes this file, which
# is a gate file: scripts/checks/gates.py then demands a new ADR.
SUPPRESSIONS_ALLOWED = {
    # ADR-0001 "Known exceptions": the header the generator writes into the
    # HTTP runtime it vendors. A string in a config file, not a suppression.
    ("frontend/openapi-ts.config.ts", "@ts-no" + "check"),
    # ADR-0002 "Accepted suppressions": the test assigns to a frozen model on
    # purpose; the assignment mypy forbids is the behaviour under test.
    ("backend/tests/core/test_config.py", "# type: ig" + "nore"),
}
SCANNED = (
    ("backend/src", "*.py"),
    ("backend/tests", "*.py"),
    ("backend/scripts", "*.py"),
    ("frontend/src", "*.ts"),
    ("frontend/src", "*.tsx"),
    ("frontend", "*.ts"),
    ("frontend", "*.js"),
    ("frontend", "*.cjs"),
)

failures: list[str] = []


def fail(rule: str, where: Path | str, fix: str, why: str) -> None:
    """Record one violation in the format every guardrail check uses."""
    location = where.relative_to(ROOT) if isinstance(where, Path) else where
    failures.append(f"FAIL [{rule}] {location}\n  Fix: {fix}\n  Why: {why}")


def feature_dirs(parent: Path) -> list[Path]:
    """Return the feature folders under ``parent``, flagging anything else found there."""
    found = []
    for entry in sorted(parent.iterdir()):
        if entry.name in IGNORED_DIRS or entry.name == "__init__.py":
            continue
        if entry.is_dir():
            found.append(entry)
        else:
            fail(
                "feature-shape",
                entry,
                f"move it into a feature folder: {parent.relative_to(ROOT)}/<feature>/. "
                "Create features with scripts/new-feature.sh <name>.",
                f"{ADR1}, 'Backend structure' and 'Frontend structure'",
            )
    return found


def mounted_routers() -> set[str]:
    """Return the features whose router app/main.py both imports and includes."""
    tree = ast.parse(BACKEND_MAIN.read_text())
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            match = re.fullmatch(r"app\.features\.(\w+)\.router", node.module)
            if match:
                for alias in node.names:
                    imported[alias.asname or alias.name] = match.group(1)
    included = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "include_router"
            and node.args
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in imported
        ):
            included.add(imported[node.args[0].id])
    return included


def check_backend() -> None:
    """Apply the feature rules to backend/src/app/features."""
    mounted = mounted_routers()
    for feature in feature_dirs(BACKEND_FEATURES):
        name = feature.name
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or not (feature / "__init__.py").exists():
            fail(
                "feature-shape",
                feature,
                "a backend feature is a snake_case package with an __init__.py. "
                "Create it with scripts/new-feature.sh <name>.",
                f"{ADR1}, 'Backend structure'",
            )
        if (feature / "router.py").exists() and name not in mounted:
            fail(
                "router-mounted",
                feature / "router.py",
                f"in backend/src/app/main.py add "
                f"`from app.features.{name}.router import router as {name}_router` "
                f"and `v1.include_router({name}_router)`.",
                f"{ADR1}, 'Backend structure': features are composed in main.py",
            )
        if not list((BACKEND_TESTS / name).glob("test_*.py")):
            fail(
                "tests-mirror",
                feature,
                f"add tests in backend/tests/features/{name}/test_*.py "
                "(with an __init__.py beside them).",
                f"{ADR1}: tests mirror src/app",
            )


def app_shell_imports() -> str:
    """Return the source of the frontend composition root as one string."""
    shell = [FRONTEND_SRC / "main.tsx", *sorted((FRONTEND_SRC / "app").rglob("*.ts*"))]
    return "\n".join(p.read_text() for p in shell if p.is_file() and ".test." not in p.name)


def check_frontend() -> None:
    """Apply the feature rules to frontend/src/features."""
    shell = app_shell_imports()
    for feature in feature_dirs(FRONTEND_FEATURES):
        name = feature.name
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
            fail(
                "feature-shape",
                feature,
                "name frontend feature folders in kebab-case. "
                "Create them with scripts/new-feature.sh <name> --frontend.",
                f"{ADR1}, 'Frontend structure'",
            )
        if not [p for p in feature.rglob("*.test.ts*") if p.is_file()]:
            fail(
                "feature-tested",
                feature,
                "put a *.test.tsx beside the feature's component.",
                f"{ADR1}, 'Frontend structure': tests live beside the code",
            )
        if f"@/features/{name}/" not in shell:
            fail(
                "feature-composed",
                feature,
                f"import and render the feature in frontend/src/app/app.tsx "
                f"(`@/features/{name}/...`). A feature nothing composes is dead code.",
                f"{ADR1}, 'Frontend structure': the app shell composes features",
            )


def check_suppressions() -> None:
    """Fail on any inline marker that switches a gate off in hand-written code."""
    seen: set[Path] = set()
    for base, pattern in SCANNED:
        folder = ROOT / base
        paths = folder.rglob(pattern) if base.count("/") else folder.glob(pattern)
        for path in sorted(paths):
            rel = path.relative_to(ROOT).as_posix()
            if path in seen or IGNORED_DIRS & set(path.parts) or rel.startswith("frontend/src/client/"):
                continue
            seen.add(path)
            for number, line in enumerate(path.read_text().splitlines(), start=1):
                match = SUPPRESSIONS.search(line)
                if match and (rel, match.group(0)) not in SUPPRESSIONS_ALLOWED:
                    fail(
                        "no-suppression",
                        f"{rel}:{number}",
                        f"remove `{match.group(0)}` and fix what the rule reports. "
                        "If the rule is wrong for this repo, change it in the config "
                        "with a new ADR (scripts/gates-lock.sh).",
                        f"{ADR2}, 'Gates are locked': a rule is switched off in "
                        "config with an ADR, never inline",
                    )


def main() -> int:
    """Run every rule and report."""
    check_backend()
    check_frontend()
    check_suppressions()
    if failures:
        sys.stderr.write("\n".join(failures) + "\n")
        sys.stderr.write(f"\nstructure: {len(failures)} violation(s)\n")
        return 1
    sys.stdout.write("structure: ok\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
