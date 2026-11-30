# Working in this repository

React frontend, FastAPI backend, one container image. The layout and how to run it are in [README.md](README.md). The reasons are in [docs/adr/](docs/adr/). This file says only what an agent needs before its first edit.

## The loop

```bash
scripts/new-feature.sh <name> --frontend
scripts/check-fast.sh
./verify.sh
```

1. **Start a feature with the scaffold.** It creates the package, mounts the router, writes tests and regenerates the API client. Leave out `--frontend` for a backend-only feature. Nothing needs registering by hand.
2. **Run `scripts/check-fast.sh` after edits.** It takes a few seconds, changes nothing, and covers the rules below.
3. **Done means `./verify.sh` is green.** It is exactly what CI runs. `SKIP_AUDIT=1 ./verify.sh` skips the two network audits when offline.

When a check fails, read its `Fix:` line and do that. Do not make a check pass by changing the check.

## Rules, and what enforces them

Each rule is a failing check, not a convention. The message names the fix.

| Rule | Instead |
|---|---|
| A feature never imports another feature. | Move what both need down: `backend/src/app/core/`, or `frontend/src/components/`, `frontend/src/hooks/`, `frontend/src/lib/`. Or compose the features in `backend/src/app/main.py` and `frontend/src/app/app.tsx`. |
| Dependencies point one way: `main` → `features` → `core`, and `app` → `features` → shared. | Same as above. |
| `frontend/src/client/` and `frontend/openapi.json` are generated. Never edit them. | Change the backend route or schema, then run `scripts/generate-client.sh`. A frontend type that looks wrong is a backend schema to change. |
| Frontend code calls the API through the generated client, never `fetch`. | Import query options from `@/client/@tanstack/react-query.gen`. |
| No barrel files: imports name the file that defines the symbol. | Import `@/features/<name>/components/<file>`, not an `index.ts`. |
| No inline suppressions (`noqa`, `type: ignore`, `eslint-disable`, `@ts-ignore`, coverage ignores). | Fix what the rule reports. |
| Gates are locked: thresholds, lint rules and check scripts do not change without a new ADR. | If you only wanted the check to pass, revert and fix the code. A real gate change needs a new ADR that names the changed files, then `scripts/gates-lock.sh <NNNN>`. |
| No new runtime dependency without an ADR. | Say what you need and why, then stop and ask. |

## Do not

- Do not commit, push or open a pull request unless you were asked to.
- Do not run `npx <tool>`: the tools are in `frontend/node_modules/.bin/`, and the scripts call them from there.
- Do not edit `docs/adr/gates.lock`; `scripts/gates-lock.sh` writes it.
- Do not edit an accepted ADR to change a decision. Write a new one.

## This app

- The stock projection is described in [docs/adr/0004-stock-projection-app.md](docs/adr/0004-stock-projection-app.md).
- Business values live in one file: `backend/src/app/features/projection/rules.py`. Do not repeat a threshold, a grouping or a default anywhere else. The frontend takes them from the generated `getProjectionContextOptions`, never from a constant of its own.
- The projection logic lives in the backend only. The frontend draws what the API returns.
- Without `APP_WAREHOUSE_ID` the app serves demo data; tests and local development rely on that.
