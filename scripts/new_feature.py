"""Create a feature with everything the architecture requires already in place.

Called by scripts/new-feature.sh. Writes a backend feature package with one
placeholder endpoint and its test, mounts the router in app/main.py and
regenerates the API client. With --frontend it also writes a component and
its test and composes the component in the app shell. The result passes
./verify.sh as it stands; replace the placeholders with the real feature.
"""

import keyword
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
MAIN = BACKEND / "src/app/main.py"
APP = FRONTEND / "src/app/app.tsx"

ROUTER = '''from fastapi import APIRouter

from app.features.{name}.schemas import {pascal}Summary

router = APIRouter(prefix="/{path}", tags=["{name}"])


@router.get("")
async def get_{name}() -> {pascal}Summary:
    """Placeholder endpoint: replace it with the feature's first real endpoint."""
    return {pascal}Summary(feature="{name}")
'''

SCHEMAS = '''from pydantic import BaseModel


class {pascal}Summary(BaseModel):
    """Placeholder response of the {name} feature: replace it with the real model."""

    feature: str
'''

ROUTER_TEST = '''from fastapi.testclient import TestClient


def test_{name}_placeholder_endpoint_answers(api_client: TestClient) -> None:
    response = api_client.get("/api/v1/{path}")

    assert response.status_code == 200
    assert response.json() == {{"feature": "{name}"}}
'''

COMPONENT = """import {{ useQuery }} from "@tanstack/react-query";
import type {{ ReactElement }} from "react";

import {{ get{pascal}Options }} from "@/client/@tanstack/react-query.gen";

/** Placeholder view of the {words} feature: replace it with the real component. */
export function {pascal}Panel(): ReactElement {{
  const result = useQuery(get{pascal}Options());

  if (result.isPending) {{
    return <p role="status">Loading {words}…</p>;
  }}
  if (result.isError) {{
    return <p role="alert">The {words} feature could not be loaded.</p>;
  }}
  return <p>{{result.data.feature}}</p>;
}}
"""

COMPONENT_TEST = """import {{ QueryClient, QueryClientProvider }} from "@tanstack/react-query";
import {{ render, screen }} from "@testing-library/react";
import {{ describe, expect, it, vi }} from "vitest";

import {{ {pascal}Panel }} from "@/features/{path}/components/{path}-panel";

function renderPanel(): void {{
  // Retries off: a failing request should surface at once, not after backoff.
  const queryClient = new QueryClient({{ defaultOptions: {{ queries: {{ retry: false }} }} }});
  render(
    <QueryClientProvider client={{queryClient}}>
      <{pascal}Panel />
    </QueryClientProvider>,
  );
}}

describe("{pascal}Panel", () => {{
  it("shows a pending message until the API answers", () => {{
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => undefined)),
    );

    renderPanel();

    expect(screen.getByRole("status")).toHaveTextContent("Loading {words}…");
  }});

  it("shows what the endpoint returns", async () => {{
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(Response.json({{ feature: "{name}" }}))),
    );

    renderPanel();

    expect(await screen.findByText("{name}")).toBeInTheDocument();
  }});

  it("reports a failure without showing the raw response", async () => {{
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response("upstream exploded", {{ status: 500 }}))),
    );

    renderPanel();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The {words} feature could not be loaded.");
    expect(alert).not.toHaveTextContent("upstream exploded");
  }});
}});
"""

USAGE = """usage: scripts/new-feature.sh <name> [--frontend]

  <name>       snake_case feature name, for example: order_items
  --frontend   also create the frontend feature and compose it in the app shell

Creates backend/src/app/features/<name>/ (router, schemas), its tests, mounts
the router in backend/src/app/main.py and regenerates the API client.
"""


def say(text: str) -> None:
    """Write one line of progress."""
    sys.stdout.write(text + "\n")


def run(cwd: Path, *argv: str) -> None:
    """Run a tool and stop the scaffold if it fails."""
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        sys.stderr.write(done.stdout + done.stderr)
        raise SystemExit(f"new-feature: `{' '.join(argv)}` failed")


def insert_after_last(text: str, pattern: str, line: str, what: str, where: Path) -> str:
    """Insert ``line`` after the last line matching ``pattern``."""
    lines = text.splitlines(keepends=True)
    hits = [i for i, existing in enumerate(lines) if re.search(pattern, existing)]
    if not hits:
        raise SystemExit(
            f"new-feature: could not find where to add the {what} in {where.relative_to(ROOT)}. "
            f"Add this line by hand: {line.strip()}"
        )
    lines.insert(hits[-1] + 1, line)
    return "".join(lines)


def write(path: Path, content: str) -> None:
    """Create one file, never overwriting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise SystemExit(f"new-feature: {path.relative_to(ROOT)} already exists")
    path.write_text(content)
    say(f"  created {path.relative_to(ROOT)}")


def backend(name: str, names: dict[str, str]) -> None:
    """Write the backend feature, mount its router, format what was touched."""
    feature = BACKEND / "src/app/features" / name
    tests = BACKEND / "tests/features" / name
    write(feature / "__init__.py", "")
    write(feature / "schemas.py", SCHEMAS.format(**names))
    write(feature / "router.py", ROUTER.format(**names))
    write(tests / "__init__.py", "")
    write(tests / "test_router.py", ROUTER_TEST.format(**names))

    main = MAIN.read_text()
    main = insert_after_last(
        main,
        r"^from app\.features\.\w+\.router import router as \w+$",
        f"from app.features.{name}.router import router as {name}_router\n",
        "router import",
        MAIN,
    )
    main = insert_after_last(
        main,
        r"^\s+v1\.include_router\(\w+\)$",
        f"    v1.include_router({name}_router)\n",
        "include_router call",
        MAIN,
    )
    MAIN.write_text(main)
    say(f"  mounted  the router in {MAIN.relative_to(ROOT)}")
    touched = ["src/app/main.py", f"src/app/features/{name}", f"tests/features/{name}"]
    run(BACKEND, "uv", "run", "--locked", "ruff", "check", "--select", "I", "--fix", "--quiet", *touched)
    run(BACKEND, "uv", "run", "--locked", "ruff", "format", "--quiet", *touched)


def frontend(names: dict[str, str]) -> None:
    """Write the frontend feature and compose it in the app shell."""
    components = FRONTEND / "src/features" / names["path"] / "components"
    write(components / f"{names['path']}-panel.tsx", COMPONENT.format(**names))
    write(components / f"{names['path']}-panel.test.tsx", COMPONENT_TEST.format(**names))

    app = APP.read_text()
    app = insert_after_last(
        app,
        r'^import \{[^}]+\} from "@/features/',
        f'import {{ {names["pascal"]}Panel }} from "@/features/{names["path"]}/components/{names["path"]}-panel";\n',
        "feature import",
        APP,
    )
    app = insert_after_last(app, r"^\s+<\w+ />$", f"        <{names['pascal']}Panel />\n", "component", APP)
    APP.write_text(app)
    say(f"  composed the component in {APP.relative_to(ROOT)}")
    run(FRONTEND, "node_modules/.bin/prettier", "--write", "--log-level", "warn", "src/app", f"src/features/{names['path']}")


def main(argv: list[str]) -> int:
    """Validate the name, then scaffold."""
    if not argv or argv[0] in ("-h", "--help"):
        sys.stdout.write(USAGE)
        return 0 if argv else 2
    name, flags = argv[0], set(argv[1:])
    if flags - {"--frontend"}:
        sys.stderr.write(USAGE)
        return 2
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or keyword.iskeyword(name):
        sys.stderr.write(f"new-feature: '{name}' is not a snake_case name (for example: order_items)\n")
        return 2
    if (BACKEND / "src/app/features" / name).exists():
        sys.stderr.write(f"new-feature: the feature '{name}' already exists\n")
        return 1

    names = {
        "name": name,
        "path": name.replace("_", "-"),
        "words": name.replace("_", " "),
        "pascal": "".join(part.capitalize() for part in name.split("_")),
    }
    say(f"new-feature: {name}")
    backend(name, names)
    run(ROOT, "scripts/generate-client.sh")
    say("  regenerated frontend/openapi.json and frontend/src/client")
    if "--frontend" in flags:
        frontend(names)
    say(
        "Done. The tree passes ./verify.sh as it is. Next:\n"
        f"  1. Replace the placeholder endpoint in backend/src/app/features/{name}/router.py\n"
        "     (handler names become client function names, so keep them unique).\n"
        "  2. After each route or schema change: scripts/generate-client.sh\n"
        "  3. scripts/check-fast.sh while you work; ./verify.sh before you finish."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
