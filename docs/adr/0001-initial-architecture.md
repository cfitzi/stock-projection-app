# 0001 — One repository, one image, feature modules on both sides

**Status:** accepted   **Date:** 2026-11-30

## Context

This is a small web application: a React frontend and a Python (FastAPI) backend, shipped as a container. It has to stay easy to run and change for a small team, perform well without tuning, and grow to more features and more replicas without a restructure.

Scale was not specified, so this ADR assumes it: tens of requests per second at peak, payloads of kilobytes, one to a few replicas. Nothing below depends on that being exact. Revisit the decisions marked with a trigger when it stops being roughly true.

There is no database yet. The app is stateless, which is what lets it run as identical replicas.

## Decision

### Repository layout

One repository holds both sides, because a feature usually changes both and should land in one reviewed commit.

```
backend/    FastAPI app, its tests, its gates (uv, pyproject.toml)
frontend/   React app, its tests, its gates (npm, Vite)
scripts/    Tasks that span both sides
docs/adr/   Decisions like this one
Dockerfile  The one production image
verify.sh   Every quality gate; CI runs exactly this
```

`backend/` and `frontend/` are independent projects with their own lockfile and their own `verify.sh`. No workspace tool (Turborepo, Nx, uv workspaces) ties them together: with two projects, two scripts are simpler than a build graph.

### One image

A single image runs one FastAPI process that serves the API under `/api` and the built React bundle on every other path (`backend/src/app/spa.py`).

- The browser talks to one origin, so there is no CORS configuration and no second deployment to keep in step.
- Vite's content-hashed files under `/assets/` are cached forever; `index.html` is always revalidated. A deploy is therefore picked up on the next page load.
- A path with no file extension falls back to `index.html` so deep links work. A missing file or an unknown `/api` path is a real 404.
- Responses over 1 KB are gzip-compressed by the process.
- The container runs as a non-root user on a read-only filesystem, one process per container. Scale by adding replicas.

**Trigger to revisit:** static traffic becomes significant, or the frontend needs to release separately from the API. Then put the bundle on a CDN or in its own web-server image and remove the mount and the gzip middleware. Nothing else changes, because the frontend already calls the API by relative URL.

### Backend structure

`src` layout, one package (`app`), organised by feature rather than by file type:

```
src/app/
  main.py          composition root: builds the app, registers feature routers
  spa.py           serves the built frontend
  features/<name>/ router.py (HTTP), schemas.py (pydantic); later service.py, models.py
  core/            config and other code every feature may use
```

Import rules, enforced by import-linter in `backend/pyproject.toml`:

1. Layers, top to bottom: `app.main` → `app.spa` → `app.features` → `app.core`. A layer imports only what is below it.
2. Features never import each other. They are composed in `main.py`. Code two features need moves down into `core`.

A feature starts with only the files it needs. Add `service.py` when a route has logic beyond translating HTTP, and a repository module when a database arrives. Routers stay thin from the start.

Configuration is one frozen `Settings` object parsed from `APP_*` environment variables at startup and injected. A bad value, such as a static directory that does not exist, stops the process at boot instead of failing a request later.

### Frontend structure

Organised by feature, with one direction of dependency: shared → features → app.

```
src/
  main.tsx           DOM bootstrap
  app/               composition root
  features/<name>/   components, hooks and logic for one feature
  client/            generated API client (never edited by hand)
  testing/           test setup, never imported by production code
```

Shared folders (`components/`, `hooks/`, `lib/`) are created when a second feature needs the same code, not before. Enforced by dependency-cruiser in `frontend/.dependency-cruiser.cjs`: shared code imports no feature, features import neither the app shell nor each other, and there are no cycles. Imports name the file; there are no barrel `index.ts` files, which defeat tree-shaking and hide cycles.

Server state lives in TanStack Query. There is no client-state library and no router yet: one page needs neither. Add a router when the second page arrives.

### API contract

The backend is the source of truth. `scripts/generate-client.sh` exports the OpenAPI schema from the code and generates a typed client and TanStack Query options into `frontend/src/client` with `@hey-api/openapi-ts`. Both the schema and the client are committed, and `verify.sh` fails if they are stale. A backend change that breaks a frontend call is therefore a compile error, not a runtime surprise.

Handler function names are the OpenAPI operation ids and so the client's function names (`get_health` → `getHealth`). They must be unique across the app; a backend test enforces it.

### Error handling

- Backend: raise specific exceptions and translate them to HTTP at the router; never catch broadly below the framework boundary. Expected absence is a return type (`X | None`), not an exception.
- Frontend: the generated client rejects on any non-2xx response, TanStack Query holds the error, and components render it. No `try`/`catch` in components. Raw error bodies are not shown to users.

### Quality gates

`./verify.sh` is the single definition of "passing". CI runs it unchanged, then builds the image and smoke-tests a running container (`scripts/smoke-test-image.sh`).

| Gate | Backend | Frontend |
|---|---|---|
| Format | ruff format | prettier |
| Lint | ruff (incl. security, async, FastAPI rules) | eslint `strictTypeChecked`, zero warnings |
| Types | mypy `strict` | tsc `strict` plus `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` |
| Architecture | import-linter | dependency-cruiser |
| Complexity | cyclomatic ≤ 10 per function, xenon B/A/A | cyclomatic ≤ 10, depth ≤ 3, params ≤ 5 |
| Tests | pytest, branch coverage ≥ 85% | vitest, coverage ≥ 85% |
| Build | (image smoke test) | `vite build` |
| Dependencies | pip-audit on the lockfile | `npm audit`, high and above |
| Contract | generated client matches the backend | |

The thresholds are strict because the codebase is new: a gate is cheap to keep from the first commit and expensive to introduce later. Changing a threshold or disabling a rule requires a new ADR.

### Runtime floor and dependencies

Python 3.14, Node 24, both pinned in the Dockerfile and in `.python-version` / `.nvmrc`. Dependencies are locked (`uv.lock`, `package-lock.json`) and installed from the lock everywhere.

| Dependency | Why it is here |
|---|---|
| fastapi, uvicorn[standard] | The framework and its server; `standard` adds uvloop and httptools. |
| pydantic-settings | Typed, validated environment configuration. |
| react, react-dom, vite | The UI library and its build tool. |
| @tanstack/react-query | Caching, deduplication and request state for server data. |
| @hey-api/openapi-ts (dev, exact pin) | Generates the API client. Pre-1.0, so pinned exactly as its authors advise. |

### Known exceptions

- **Generated client runtime is not type-checked.** `@hey-api/openapi-ts` copies an HTTP runtime into `src/client/client` and `src/client/core` that does not compile under `exactOptionalPropertyTypes`. TypeScript has no per-folder flags, so `frontend/openapi-ts.config.ts` adds `// @ts-nocheck` to those vendored files only. Files generated from our schema, and all hand-written code, keep the full flag set. `src/client` is also excluded from lint, formatting and coverage: it is generator output. Revisit when the generator's runtime compiles cleanly.
- **`js-yaml` override.** `@hey-api/openapi-ts` 0.99.0 pins a `js-yaml` version with known denial-of-service advisories. `frontend/package.json` overrides it to the patched 4.3.2. Remove the override once the generator depends on a fixed version.
- **No accessibility lint.** `eslint-plugin-jsx-a11y` does not yet support ESLint 10, and the alternative was staying on an ESLint release that is out of support. Add the plugin when it supports ESLint 10.

## Consequences

- A change to an endpoint is one commit: route, schema, regenerated client, UI, all proven by one script.
- Adding a feature means adding a folder on each side and one line in each composition root. Nothing existing has to be edited to make room.
- Frontend and backend release together. That is the price of one image, and the first thing to undo if the two need different release cadences.
- The process compresses and serves static files itself. This is fine at the assumed scale and wasteful well beyond it; see the trigger above.
- Not included yet, each to be added by its own ADR when first needed: a database and migrations, authentication, a frontend router, end-to-end browser tests, structured logging and tracing, and a deployment target.
