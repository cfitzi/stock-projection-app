# App

A small web application: React frontend, FastAPI backend, deployed as a Databricks App.

This repository is a copy of the [React and FastAPI skeleton](https://github.com/cfitzi/react-fastapi-skeleton) with a Databricks Apps deployment added. How it is deployed, and what has not been verified yet, is in [docs/adr/0003-databricks-apps.md](docs/adr/0003-databricks-apps.md).

The reasoning behind the structure is in [docs/adr/0001-initial-architecture.md](docs/adr/0001-initial-architecture.md). Read that before changing the layout. How the structure is enforced, for people and for coding agents, is in [docs/adr/0002-agent-guardrails.md](docs/adr/0002-agent-guardrails.md). Coding agents start at [AGENTS.md](AGENTS.md).

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.14 for you)
- Node 24
- Docker, only for building and running the image

## Quickstart

```bash
(cd backend && uv sync)
(cd frontend && npm ci)
scripts/dev.sh
```

Open <http://localhost:5173>. The API reloads on save and the UI hot-reloads. Interactive API docs are at <http://localhost:8000/api/docs>.

To run the production image instead:

```bash
docker compose up --build
```

Then open <http://localhost:8000>.

## Commands

| Command | What it does |
|---|---|
| `scripts/dev.sh` | API on :8000 and Vite on :5173, both with reload |
| `./verify.sh` | Every quality gate. CI runs exactly this. |
| `scripts/check-fast.sh` | The architecture rules in a few seconds. Run it after edits; it changes nothing. |
| `scripts/new-feature.sh <name> [--frontend]` | Create a feature that already satisfies every rule |
| `backend/verify.sh`, `frontend/verify.sh` | The gates for one side |
| `scripts/generate-client.sh` | Regenerate the typed API client after a backend change |
| `scripts/smoke-test-image.sh` | Build the image and test a running container |
| `scripts/smoke-test-databricks-app.sh` | Build the Databricks deploy tree and start it the way Databricks Apps do |
| `scripts/databricks-app.sh build <dir>` | Assemble the Databricks deploy tree in a directory |
| `scripts/gates-lock.sh <NNNN>` | Record a deliberate gate change under a new ADR |
| `scripts/agent-eval/run.sh <agent>` | Give a coding agent four canonical tasks in fresh worktrees and score the result. Costs agent usage; not part of `./verify.sh`. |

Set `SKIP_AUDIT=1` to skip the dependency audits when working offline.

## Layout

```
.
├── backend/
│   ├── src/app/
│   │   ├── main.py              composition root: builds the app, registers routers
│   │   ├── spa.py               serves the built frontend in production
│   │   ├── core/                config and code every feature may use
│   │   └── features/
│   │       └── health/          one folder per feature
│   │           ├── router.py    HTTP endpoints
│   │           └── schemas.py   request and response models
│   ├── tests/                   mirrors src/app
│   ├── scripts/                 export_openapi.py
│   ├── pyproject.toml           dependencies and every backend gate threshold
│   └── verify.sh
├── frontend/
│   ├── src/
│   │   ├── main.tsx             DOM bootstrap
│   │   ├── app/                 composition root
│   │   ├── features/
│   │   │   └── health/          one folder per feature, tests beside the code
│   │   ├── client/              GENERATED API client: do not edit
│   │   └── testing/             test setup
│   ├── openapi.json             GENERATED API schema
│   └── verify.sh
├── scripts/                     tasks that span both sides
│   ├── checks/                  the guardrail checks ./verify.sh runs
│   └── agent-hooks/             the two scripts every agent hook calls
├── docs/adr/                    architecture decisions, and gates.lock
├── AGENTS.md                    instructions for coding agents
├── Dockerfile                   the one production image
├── compose.yaml                 runs that image locally
└── verify.sh                    all gates
```

Two rules keep this modular, and both are enforced by the gates rather than by convention:

- **Dependencies point one way.** Backend: `main` → `features` → `core`. Frontend: `app` → `features` → shared code.
- **Features never import each other.** They meet only in the composition root. Code two features need moves down a layer.

## Adding a feature

```bash
scripts/new-feature.sh notes --frontend
```

This creates `backend/src/app/features/notes/` with a placeholder endpoint and its test, mounts the router in `main.py`, regenerates the API client, and creates `frontend/src/features/notes/` with a component composed in the app shell. Nothing needs registering by hand, and the tree passes `./verify.sh` as it is. Then:

1. **Backend.** Replace the placeholder endpoint. Give each handler a unique function name, because it becomes the client function name.
2. **Contract.** Run `scripts/generate-client.sh` after every route or schema change.
3. **Frontend.** Replace the placeholder component, using the generated query options from `@/client/@tanstack/react-query.gen`.
4. **Prove it.** `scripts/check-fast.sh` while you work, `./verify.sh` when you are done.

Add files as a feature needs them: a `service.py` when a route has real logic, shared frontend folders (`components/`, `hooks/`, `lib/`) when a second feature needs the same code.

## Changing a gate

Thresholds, lint and architecture rules, and the check scripts are locked to the ADR that last changed them. A change fails `./verify.sh` until a new ADR names the changed files and `scripts/gates-lock.sh <NNNN>` records it. The details are in [docs/adr/0002-agent-guardrails.md](docs/adr/0002-agent-guardrails.md).

## Deploying to Databricks

Databricks Apps run from source and see one directory, so CI assembles a deploy tree (backend, built frontend, `app.yaml`) and publishes it to the branch `databricks`. The Databricks app points at that branch.

1. Merge to `main`.
2. The `verify` workflow runs the gates and the Databricks smoke test.
3. The `databricks` workflow publishes the tree as a commit on the `databricks` branch.
4. Databricks deploys that branch: automatically if auto deploy is on, otherwise with `databricks apps deploy <app-name> --git-branch databricks`.

The one-time setup in Databricks, and the points that only a first real deployment can confirm (Python 3.14 on the platform among them), are in [docs/adr/0003-databricks-apps.md](docs/adr/0003-databricks-apps.md). Do not edit the `databricks` branch by hand.

To pull in improvements from the skeleton: `git fetch upstream`, then `git merge upstream/main`.

## Configuration

The backend reads `APP_*` environment variables once at startup. A static directory that does not exist stops the process at boot.

| Variable | Default | Meaning |
|---|---|---|
| `APP_VERSION` | `0.0.0-dev` | Build identifier, reported by `/api/v1/health`. On Databricks it is the commit id in the deploy tree's `VERSION` file; in the image it is the `APP_VERSION` build argument. |
| `APP_STATIC_DIR` | unset | Directory of the built frontend. Set on Databricks and in the image; unset locally, where Vite serves the UI. |

The frontend has no configuration: it calls the API on its own origin.
