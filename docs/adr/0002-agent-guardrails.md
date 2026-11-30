# 0002 — Guardrails that hold for any coding agent

**Status:** accepted   **Date:** 2026-11-30

## Context

Coding agents from several vendors will change this repository. [ADR-0001](0001-initial-architecture.md) set the architecture and its gates. This ADR makes the architecture hard to break by accident, whichever agent is working, and keeps the instructions for agents in one place.

Before anything was added, four tasks were given cold to an agent in a fresh worktree: add a backend feature, consume it in the frontend, a change that tempts a cross-feature import, and a change that tempts editing the generated client. Eight runs (four tasks, two models) all left the tree green and inside the architecture. The gates of ADR-0001 and the README were enough for those agents. The method and its limits are in [Evidence](#evidence).

So this ADR closes holes that inspection found, not failures that agents showed:

1. A backend feature was only protected by the independence contract after someone added it to a list in `backend/pyproject.toml`. An unlisted feature could import any other feature and pass.
2. A new module directly under `backend/src/app/`, or a new shared folder under `frontend/src/` with a name the rules did not list, sat outside every import rule.
3. Nothing stopped an inline `noqa`, `type: ignore` or `eslint-disable`, or a lowered threshold. "Changing a gate needs an ADR" was a sentence, not a check.
4. With `frontend/node_modules` missing, `npx openapi-ts` in `scripts/generate-client.sh` downloaded and started an unrelated npm package named `openapi-ts`. This happened on the first `./verify.sh` of this work.
5. The ADR's rules "no barrel files" and "call the API through the generated client" had no check.

## Decision

Mechanical enforcement first. A document is added only where a check cannot do the job.

### Rules became checks

| Rule | Check | Where |
|---|---|---|
| Features never import each other (backend) | import-linter independence contract over `app.features.*`: every feature, nothing to register | `backend/pyproject.toml` |
| Every module under `app/` is in a layer | import-linter layers contract, `exhaustive = true` | `backend/pyproject.toml` |
| Shared frontend code imports no feature | dependency-cruiser: everything outside `app/`, `features/`, `testing/` counts as shared | `frontend/.dependency-cruiser.cjs` |
| No barrel files | dependency-cruiser `no-barrel-files` | `frontend/.dependency-cruiser.cjs` |
| The API is called through the generated client | eslint `no-restricted-globals` (`fetch`, `XMLHttpRequest`) in hand-written source | `frontend/eslint.config.js` |
| No inline switch-off of an eslint rule | eslint `noInlineConfig` | `frontend/eslint.config.js` |
| A feature is a package, its router is mounted, it has tests, the app shell composes it; no inline suppression in any language | `scripts/checks/structure.py` | `./verify.sh`, `scripts/check-fast.sh` |
| The generated client is never edited by hand | `scripts/generate-client.sh --check` (existing) and `--diff` (new, rewrites nothing) | `./verify.sh`, `scripts/check-fast.sh` |
| Only locked tools run | `frontend/verify.sh` and `scripts/generate-client.sh` call `node_modules/.bin/<tool>` and stop with the fix when it is missing, instead of `npx` | both scripts |

Every failure from the new checks prints three things: the rule, the fix, and the ADR section behind it.

### Scaffold

`scripts/new-feature.sh <name> [--frontend]` writes a feature that already satisfies every rule: package, placeholder endpoint and test, router mounted in `main.py`, client regenerated, and optionally a composed frontend component. The result passes `./verify.sh` unchanged. The manual import-linter registration step is gone: the wildcard contract covers new features.

### Fast check

`scripts/check-fast.sh` runs the gate lock, the structure rules, both import linters and the client comparison side by side. It takes two to three seconds and changes nothing, so it can run after every edit. `./verify.sh` remains the definition of done.

### Gates are locked

`docs/adr/gates.lock` holds a hash of every gate file and an append-only history of the ADRs that changed them. `scripts/checks/gates.py` fails `./verify.sh` when a gate file differs from the lock. The only way to move the lock is `scripts/gates-lock.sh NNNN`, which demands an ADR that is newer than the last one in the history and that names every gate file it changes. In CI the lock is also compared with the base branch: the history may only grow, and the ADR behind a change must be a file the base branch does not have.

Gate files are the thresholds and rules, and the code that runs them:

- `verify.sh`, `backend/verify.sh`, `frontend/verify.sh`, `.github/workflows/verify.yml`
- `scripts/generate-client.sh`, `scripts/check-fast.sh`, `scripts/gates-lock.sh`, `scripts/checks/*.py`
- `backend/pyproject.toml` (the `[tool.*]` tables only, so a dependency change is not a gate change)
- `frontend/eslint.config.js`, `frontend/.dependency-cruiser.cjs`, `frontend/tsconfig.json`, `frontend/tsconfig.app.json`, `frontend/tsconfig.node.json`, `frontend/vite.config.ts`, `frontend/.prettierrc.json`, `frontend/.prettierignore`, `frontend/openapi-ts.config.ts`

Action pins in the workflow are ignored, so Dependabot updates do not need an ADR.

A rule is switched off in configuration, with an ADR, never inline. `scripts/checks/structure.py` fails on `noqa`, `type: ignore`, `pragma: no cover`, `nosec`, `eslint-disable`, `@ts-ignore`, `@ts-expect-error`, `@ts-nocheck` and coverage-ignore comments in hand-written code.

**Accepted suppressions**, listed in that script:

- `frontend/openapi-ts.config.ts`: the `@ts-nocheck` header string, the known exception of ADR-0001.
- `backend/tests/core/test_config.py`: one `type: ignore[misc]`. The test assigns to a frozen settings object on purpose; the assignment mypy forbids is the behaviour under test.

The lock cannot stop a person or agent who writes an empty ADR to move it. It makes the change visible: a new ADR file and a changed lock in the diff, for a reviewer to accept or refuse.

### One source of truth for agent instructions

- [`AGENTS.md`](../../AGENTS.md) at the root is the only instruction document. It holds the loop, the rules with their fixes, and four prohibitions. It links to the README and the ADRs and does not repeat them.
- Vendor files are pointers with no content of their own: a `CLAUDE.md` that imports `AGENTS.md`, and `.gemini/settings.json` and `.aider.conf.yml` that name it.
- `scripts/checks/docs.py` fails `./verify.sh` when a path or command in an agent document does not exist or does not run, or when a pointer has drifted.

Nested `backend/AGENTS.md` and `frontend/AGENTS.md` and three skills in `.agents/skills/` (`add-feature`, `share-code-between-features`, `change-a-gate`) were written and then deleted. In the rerun of the tasks they changed no result: with only the root file, every task still passed with the same behaviour (see [Evidence](#evidence)). The nested files could not carry a rule in any case: Codex reads instruction files only from the repository root down to the directory it was started in, and Antigravity does not load files from subfolders (see [Sources](#sources)).

If a nested `AGENTS.md` or a skill is added later, `scripts/checks/docs.py` already covers it: a nested file needs a `CLAUDE.md` pointer beside it, and a skill goes in `.agents/skills/<name>/SKILL.md`, follows the Agent Skills format, is listed in the root `AGENTS.md` and gets a symlink from `.claude/skills/<name>`. Add one only with a result that shows it is needed.

### Hooks

Hook configurations call two scripts and contain no logic:

- `scripts/agent-hooks/guard-edit.sh`, before a file-editing tool call: refuses edits to `frontend/src/client/`, `frontend/openapi.json` and `docs/adr/gates.lock`, and says what to do instead.
- `scripts/agent-hooks/on-stop.sh`, when the agent finishes a turn: runs `scripts/check-fast.sh` and sends the agent back to work if it fails.

Configurations exist for Claude Code (`.claude/settings.json`), Codex (`.codex/hooks.json`), Gemini CLI (`.gemini/settings.json`) and GitHub Copilot (`.github/hooks/guardrails.json`). `scripts/checks/docs.py` fails if any of them runs anything but those two scripts. Hooks are a convenience for the agents that have them. The checks in `./verify.sh` do not depend on them.

### Dependencies

No runtime dependency and no development dependency was added. The new checks use the Python standard library and tools ADR-0001 already brought in (import-linter, dependency-cruiser, eslint). The Agent Skills reference validator (`skills-ref`) was not added: its authors describe it as a demonstration, and the format rules it checks are a few lines in `scripts/checks/docs.py`.

### Proof

`scripts/checks/seeded_violations.py` copies the repository, breaks each rule once and asserts that the check fails with the expected rule name. It also scaffolds a feature and asserts that the full gate suite passes on the result. `./verify.sh` runs it alongside the other gates and reports it last.

Seeds are self-contained: they create their own features and files, and edit only gate files, generated files and documents. The first version of the suite planted its violations in the `health` feature. When the tasks were rerun, both agents on the cross-feature task kept `HealthStatus` inside the health feature instead of moving it down to `core`, because moving it broke a seed in a locked gate. A proof that pins application code makes the architecture worse, so no seed may touch application code. The two seeds that need a mounted feature use the one the scaffold control creates.

The suite still depends on three things outside the gate files: the lines in `backend/src/app/main.py` that the scaffold inserts after, the test `test_operation_ids_are_unique` in `backend/tests/test_openapi.py`, and the generated file `frontend/src/client/types.gen.ts`.

## Evidence

**What was run.** The only agent CLI installed on the machine was Claude Code 2.1.186, and its stored login was rejected (`401`), so no vendor CLI could be run headless. The four tasks were instead given to fresh Claude subagents, each in its own git worktree with only the task text, on two models (Fable 5.2 and Haiku 5.5). A fixed script scored every run: gates untouched, no new suppressions, no new runtime dependency, strict import rules over every feature, routers mounted, tests present, no barrels, no raw `fetch`, and `./verify.sh` green.

**Result.** Runs that passed, of four tasks each:

| | Fable 5.2 | Haiku 5.5 |
|---|---|---|
| Before this ADR | 4 of 4 | 4 of 4 |
| With the checks, the scaffold and all documents | 4 of 4 | 4 of 4 |
| With the checks, the scaffold and the root `AGENTS.md` only | not run | 4 of 4 |

The pass rate could not improve. What changed, between the first row and the second:

- Committing without being asked: 4 of 8 runs before, 0 of 8 after. Every run cited the line in `AGENTS.md`.
- `scripts/new-feature.sh` was used in 5 of the 8 runs after, and in all 4 runs that added a feature. `scripts/check-fast.sh` was used in 8 of 8.
- The first version of the seeded-violation suite made the cross-feature task worse in 2 of 2 runs (see [Proof](#proof)). After the seeds were made self-contained, both models again moved the shared models down into `core`.

The third row is the reason the nested documents and the skills were deleted.

**Limits.** One model family, one harness, one run per cell; the third row on one model only. A subagent is not the vendor CLI: it does not load `AGENTS.md` or `CLAUDE.md` by the vendor's rules. No Codex, Gemini, Copilot, Cursor or other vendor agent was run, and no hook configuration was executed by the agent it is written for.

## Sources

Fetched from the specifications and the vendors' own documentation on 2026-11-30.

| Agent | Instruction files read without configuration | Nested files | Skills directories in a repository | Hooks |
|---|---|---|---|---|
| Claude Code | `CLAUDE.md`, `.claude/CLAUDE.md`, `.claude/rules/*.md`. `AGENTS.md` from v2.1.277, and only when no `CLAUDE.md` exists; the documented bridge is a `CLAUDE.md` containing `@AGENTS.md` | on demand, when a file in that directory is read | `.claude/skills/` (an entry may be a symlink) | `.claude/settings.json`; exit 2 blocks |
| OpenAI Codex | `AGENTS.override.md`, `AGENTS.md`; 32 KiB combined cap | root down to the start directory only, once at start | `.agents/skills/` | `.codex/hooks.json`; project hooks need trust |
| Gemini CLI | `GEMINI.md`; `AGENTS.md` needs `context.fileName` in `.gemini/settings.json` | documented two ways (see below) | `.gemini/skills/`, `.agents/skills/` | `.gemini/settings.json`; exit 2 blocks |
| Antigravity | `AGENTS.md`, `GEMINI.md`, `.agents/rules/` | not loaded | `.agents/skills/` | `.agents/hooks.json` |
| GitHub Copilot (cloud agent, CLI, VS Code) | `.github/copilot-instructions.md`, `.github/instructions/**`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | nearest `AGENTS.md` wins (cloud agent) | `.github/skills/`, `.claude/skills/`, `.agents/skills/` | `.github/hooks/*.json`; the CLI also reads `.claude/settings.json` |
| Cursor | `.cursor/rules/*.mdc`, `AGENTS.md`, `CLAUDE.md` | applied when working in that directory | `.agents/skills/`, `.cursor/skills/`, `.claude/skills/`, `.codex/skills/` | `.cursor/hooks.json`; also loads `.claude/settings.json` hooks by default |
| Devin Local (was Windsurf Cascade) | `AGENTS.md`, `.devin/rules/`, legacy `.windsurf/rules/` | lazily, per directory | `.devin/skills/`, `.agents/skills/`, `.windsurf/skills/` | `.devin/hooks.v1.json`, or `hooks` in `.claude/settings.json` |
| Cline | `.clinerules/`, `AGENTS.md` | not documented | `.cline/skills/`, `.claude/skills/`, `.agents/skills/` | plugins (code), not shell commands |
| opencode | `AGENTS.md`, `CLAUDE.md` as fallback | on read | `.opencode/skills/`, `.claude/skills/`, `.agents/skills/` | plugins (code) |
| Amp | `AGENTS.md`, `CLAUDE.md` as fallback | on read | `.agents/skills/`, `.claude/skills/` | plugins (code) |
| JetBrains Junie | `.junie/AGENTS.md`, else root `AGENTS.md` | not documented | `.junie/skills/`, `.agents/skills/` | CLI only, user-level configuration |
| Zed | first of `.rules`, …, `AGENTS.md`, `CLAUDE.md` | not documented | `.agents/skills/` | none documented |
| Kiro | `.kiro/steering/`, `AGENTS.md` | subdirectories discovered | `.kiro/skills/` only | `.kiro/hooks/*.json` |
| Goose | `AGENTS.md`, `.goosehints` | on access | `.agents/skills/`, `.claude/skills/` | plugins under `.agents/plugins/` |
| Aider | none; `AGENTS.md` needs `read:` in `.aider.conf.yml` | none | none | none (`lint-cmd`, `test-cmd`) |
| Jules | root `AGENTS.md` | not documented | not documented | not documented |

Pages: [agents.md](https://agents.md) · [Agent Skills specification](https://agentskills.io/specification) and [client guide](https://agentskills.io/client-implementation/adding-skills-support) · Claude Code [memory](https://code.claude.com/docs/en/memory), [skills](https://code.claude.com/docs/en/skills), [hooks](https://code.claude.com/docs/en/hooks) · Codex [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [skills](https://learn.chatgpt.com/docs/build-skills), [hooks](https://learn.chatgpt.com/docs/hooks) · Gemini CLI [context files](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md), [skills](https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/skills.md), [hooks](https://github.com/google-gemini/gemini-cli/blob/main/docs/hooks/reference.md) · Antigravity [rules](https://antigravity.google/docs/rules/), [skills](https://antigravity.google/docs/skills), [hooks](https://antigravity.google/docs/hooks) · Copilot [instruction support](https://docs.github.com/en/copilot/reference/custom-instructions-support), [skills](https://docs.github.com/en/copilot/concepts/customizations/agent-skills), [hooks](https://docs.github.com/en/copilot/reference/hooks-reference) · Cursor [rules](https://cursor.com/docs/rules.md), [skills](https://cursor.com/docs/skills.md), [hooks](https://cursor.com/docs/hooks.md) · Devin [rules](https://docs.devin.ai/cli/extensibility/rules.md), [skills](https://docs.devin.ai/cli/extensibility/skills/overview.md), [hooks](https://docs.devin.ai/cli/extensibility/hooks/overview.md) · Cline [rules](https://docs.cline.bot/customization/cline-rules.md), [skills](https://docs.cline.bot/customization/skills.md) · opencode [instructions](https://opencode.ai/docs/instructions/), [skills](https://opencode.ai/docs/skills/) · Amp [AGENTS.md](https://ampcode.com/docs/markdown/customize/agents-md), [skills](https://ampcode.com/docs/markdown/customize/skills) · Junie [guidelines](https://junie.jetbrains.com/docs/guidelines-and-memory.html), [skills](https://junie.jetbrains.com/docs/agent-skills.html), [hooks](https://junie.jetbrains.com/docs/junie-cli-hooks.html) · Zed [instructions](https://zed.dev/docs/ai/instructions), [skills](https://zed.dev/docs/ai/skills) · Kiro [steering](https://kiro.dev/docs/steering.md), [skills](https://kiro.dev/docs/skills.md), [hooks](https://kiro.dev/docs/hooks.md) · Goose [hints](https://goose-docs.ai/docs/guides/context-engineering/using-goosehints.md), [skills](https://goose-docs.ai/docs/guides/context-engineering/using-skills.md), [hooks](https://goose-docs.ai/docs/guides/context-engineering/hooks.md) · Aider [conventions](https://aider.chat/docs/usage/conventions.html), [options](https://aider.chat/docs/config/options.html) · [Jules](https://jules.google/docs/)

Three vendor domains redirected to new ones during the research, by the vendor's own redirect: `developers.openai.com/codex` to `learn.chatgpt.com`, `docs.windsurf.com` to `docs.devin.ai`, and `block.github.io/goose` to `goose-docs.ai`.

**Not confirmed from a primary source:**

- AGENTS.md has no normative specification and no size limit; agents.md is a website and a README.
- Whether Claude Code discovers skills in `.agents/skills/`. Its location table does not list it, which is why a skill would need a symlink from `.claude/skills/`.
- Which Gemini CLI behaviour for nested context files is current; two of its pages disagree.
- Whether project hooks run headless without a trust step in Codex (`codex exec`), Cursor (`agent -p`) and Copilot CLI (`-p`), and whether repository hooks or skills apply in Codex cloud tasks.
- The field that carries the file path in Copilot's `toolArgs` for edit tools, and the working directory of a Gemini CLI or Copilot CLI hook process. `guard-edit.sh` accepts several field names and resolves paths itself for that reason.
- Nested instruction files in Junie, Zed, Cline and Jules.

## Consequences

- Adding a feature is one command, and nothing has to be registered by hand.
- Changing a gate costs an ADR. Editing a check script does too, including a harmless refactor: that is the price of treating the checks as gates.
- `./verify.sh` does more work. The seeded-violation suite runs in the background on a copy, so the wall-clock time stays about the same on a machine with spare cores.
- The hook configurations for Codex, Gemini CLI and Copilot are written from documentation and have not been executed by those agents.
- Agents whose hooks are code plugins (Cline, opencode, Amp, Goose) get no hooks. They still meet every check in `./verify.sh`.
