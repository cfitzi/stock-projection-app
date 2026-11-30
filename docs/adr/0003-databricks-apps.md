# 0003 — Deploy to Databricks Apps from a deploy branch

**Status:** accepted   **Date:** 2026-11-30

## Context

This repository is a copy of the React and FastAPI skeleton, made to run as a Databricks App. [ADR-0001](0001-initial-architecture.md) ships the app as one container image and leaves the deployment target to a later ADR. This is that ADR.

Databricks Apps do not fit the image. From the Databricks documentation, read on 2026-11-30:

- An app is deployed from source files. The documentation describes no way to run a custom image. ([deploy](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/deploy))
- An app sees one directory. With a Git source and a source code path, "the app treats that directory as the top-level directory and can't access files outside of it". `app.yaml` must be at its root. ([deploy](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/deploy), [app runtime](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/app-runtime))
- At deploy the platform runs `pip install -r requirements.txt` if that file exists, otherwise `uv sync` if `pyproject.toml` and `uv.lock` both exist. Only a uv project can choose its Python version; pip apps run on Python 3.11. ([dependencies](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/dependencies))
- The platform's Node.js is version 22, and a frontend built there needs its build tools under `dependencies` and a `package.json` at the app root. ([system environment](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/system-env), [dependencies](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/dependencies))
- The app must listen on the port in `DATABRICKS_APP_PORT`. ([system environment](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/system-env))
- An app can be deployed from a Git branch, tag or commit, and can redeploy on each push to a branch of a private GitHub repository. ([deploy](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/deploy))

The repository has two projects, `backend/` and `frontend/`, the frontend needs Node 24 and keeps its build tools in `devDependencies`, and no single directory holds both a runnable backend and a built frontend.

## Decision

### CI builds a deploy tree and publishes it to a branch

The app that Databricks runs is a directory that CI assembles and commits to the branch `databricks`. The Databricks app points at that branch. `main` stays as it is: two projects, no built files.

`scripts/databricks-app.sh build <dir>` assembles the tree:

```
app.yaml                      from backend/app.yaml
pyproject.toml, uv.lock       from backend/, so the platform runs `uv sync`
.python-version               from backend/
src/                          the backend package
scripts/serve_databricks.py   the launcher
static/                       the frontend, built here with the locked toolchain
VERSION                       the short commit id, reported by /api/v1/health
```

The frontend is built in CI with Node 24 and the locked tools, so the platform needs no Node.js, no build step and no change to `frontend/package.json`. The tree has no `package.json` and no `requirements.txt`, so the platform treats it as a uv project.

`scripts/databricks-app.sh publish` builds the tree from a clean checkout and pushes it as one commit on top of the deploy branch. It writes the commit directly and never checks the branch out.

The alternative was to let Databricks build the frontend: a `package.json` at the repository root, build tools moved into `dependencies`, and Node 22. That bends the repository around the platform, and the build would no longer use the toolchain that `./verify.sh` proves.

### How the app starts

`backend/app.yaml` runs `uv run python scripts/serve_databricks.py`. The launcher reads the port from `DATABRICKS_APP_PORT` and the host from `UVICORN_HOST`, which `app.yaml` sets to `0.0.0.0`, and points the app at `static/` and `VERSION` beside it. It resolves those paths from its own location.

A launcher is used instead of `uvicorn ... --port $DATABRICKS_APP_PORT` because the documentation says the port is "substituted" into the command but does not show the placeholder syntax, and does not state the working directory. The launcher depends only on the environment variable, which is documented.

`app.yaml` also sets `UV_NO_DEV=1`, so linters and test tools are not part of the running environment, and a health check on `/api/v1/health`.

### Proof and pipeline

`scripts/smoke-test-databricks-app.sh` builds the tree, runs `uv sync` in it, starts the command from `app.yaml` with the environment from `app.yaml` and a port in `DATABRICKS_APP_PORT`, and asserts what the image smoke test asserts: the health endpoint reports the built version, the frontend and a deep link are served, a hashed asset is cached and compressed, and an unknown API path is a 404.

- `.github/workflows/verify.yml` gains a job, `databricks-app`, that runs the smoke test on every pull request and push. This is the gate change this ADR records; no existing job or step changed.
- `.github/workflows/databricks.yml` runs after `verify` has passed for a push to `main`. It runs the smoke test again and then publishes the deploy branch.

### A fix to the seeded-violation suite

Recording the gate change above exposed a bug inherited from the skeleton. `scripts/checks/seeded_violations.py` hard-coded the numbers 0002 and 0003 for "the ADR that holds the lock" and "the next ADR", so its gate seeds collided with this ADR as soon as it existed. The seeds now read both numbers from `docs/adr/gates.lock`. No rule and no expected message changed. The skeleton has the same bug and will meet it on its first new ADR.

### One-time setup in Databricks

Not done by this change. With Databricks CLI 1.14.0 or later:

```bash
databricks apps create <app-name> --git-url https://github.com/<owner>/<repo> --git-provider gitHub
databricks apps deploy <app-name> --git-branch databricks
```

The tree is at the root of the deploy branch, so no source code path is needed. A private repository needs a Git credential on the app's service principal. "Auto deploy on push" can be switched on for the branch so that each publish redeploys; the documentation says this needs a private repository.

### The image stays

The `Dockerfile`, `compose.yaml`, `scripts/smoke-test-image.sh` and the `image` job are unchanged. They are how the skeleton this repository tracks proves its own packaging, and removing them would make every merge from it conflict. They are not what Databricks runs.

## Not verified

No deployment to Databricks was made. The smoke test is an emulation: it proves the tree is complete and the command works on a machine with uv. It cannot prove what the platform decides:

- **Python 3.14.** The backend requires Python 3.14. The documentation says a uv app can use "any Python version" through `requires-python`, and does not say which versions are available or whether uv may download one. If 3.14 is not available, the Python floor has to drop. That changes `backend/pyproject.toml` (`target-version`, `python_version`), which are gates, and needs its own ADR.
- **`uv run` in the command.** The documentation has no `app.yaml` example for a uv app. `uv` is in the runtime (version 0.13.5 is listed), but whether it is on the path of the app process is not stated. If it is not, the command becomes `['python', 'scripts/serve_databricks.py']`, provided the platform starts the process inside the synced environment.
- **Working directory.** The command uses a relative path to the launcher, which assumes the process starts in the app root. The default command (`python <first .py file in the root>`) suggests it does.
- **Whether `UV_NO_DEV` reaches the deploy-time `uv sync`.** If it does not, the development tools are installed at deploy and removed again when `uv run` starts.
- **The workflows.** Neither workflow has run on GitHub.

The first real deployment settles all of these. Until then, treat a green smoke test as "ready to try", not "deployed".

## Consequences

- Deploying is a merge to `main`. CI proves the gates, proves the tree starts, and publishes a commit to `databricks`; Databricks deploys that commit.
- The deploy branch holds built files and shares no history with `main`. Nobody edits it by hand.
- Two packagings exist, the image and the deploy tree, and both are smoke-tested. The cost is a second CI job; the benefit is that changes from the skeleton still merge cleanly.
- The app is still stateless and has no Databricks dependency. Calling a SQL warehouse or reading the signed-in user from the `X-Forwarded-*` headers the platform adds is a later change, and the Databricks SDK would be a new runtime dependency with its own ADR.
- A request reaches the app only through the Databricks proxy, which authenticates the user first. The app does no authentication of its own.
