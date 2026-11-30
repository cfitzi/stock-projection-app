# 0004 — The stock projection app, its Databricks dependencies and its one set of rules

**Status:** accepted   **Date:** 2026-11-30

## Context

This repository was cloned from the React and FastAPI skeleton for Databricks Apps to rebuild the Streamlit *stock projection simulator*: an app that projects finished-goods stock per country and material from the gold layer (`psq_supply_chain_gold.scct`), raises stockout and days-on-hand alerts, and lets a planner try a what-if next to live data.

The Streamlit app showed everything at once: eight settings in a top bar, eleven filters, four tabs and a matrix of about thirty key figures. New users were overwhelmed. A visual draft of a calmer app was agreed first; this ADR records how that draft was built on the skeleton.

[ADR-0003](0003-databricks-apps.md) left two things open: "Calling a SQL warehouse or reading the signed-in user from the `X-Forwarded-*` headers the platform adds is a later change, and the Databricks SDK would be a new runtime dependency with its own ADR." This is that ADR.

## Decision

### Three new runtime dependencies

Approved by the repository owner on 2026-11-30, before they were added:

| Dependency | Why |
|---|---|
| `databricks-sql-connector` | Runs the gold queries on a SQL warehouse. The same client the Streamlit app used. |
| `databricks-sdk` | Reads the workspace host and the app service principal's credentials from the environment Databricks Apps provide. |
| `openpyxl` | Writes the Excel export. |

`types-openpyxl` joins the development group so the export is type-checked. The connector installs pandas as its own dependency; the app does not import it, and the projection engine is plain Python. Not added: pandas as a direct dependency, Streamlit, Plotly, pyarrow, and any frontend library. The chart is drawn as SVG by hand.

No threshold and no lint, type or architecture rule changed: `backend/pyproject.toml` gained dependencies only, and `scripts/checks/gates.py` hashes its `[tool]` tables, which are untouched. One gate file did change, for the reason below.

### A fix to the seeded-violation suite

`scripts/checks/seeded_violations.py` named its seed ADR "the number after the ADR that holds the lock". The lock was held by ADR-0003, so the seeds wrote a `0004-seed.md`. An ADR that changes no gate is never recorded in `docs/adr/gates.lock`, so the seed landed beside this file, `scripts/gates-lock.sh` found two ADRs numbered 0004, and two seeds failed: "new ADR that does not name the gate it changes" and the control "a gate change with a proper ADR is accepted". They failed because this file existed, not because of anything in the app.

The suite now takes the number after the newest ADR in `docs/adr/`. No rule and no expected message changed. The repository owner approved the change on 2026-11-30, and it is why the gates are now locked under this ADR.

ADR-0003 fixed a first version of the same flaw. The skeleton still has this one and will meet it on its first ADR that leaves the gates alone.

### One backend feature, three frontend screens

```
backend/src/app/
  core/            identity (who is asking), warehouse (SQL access), cache, clock
  features/projection/
    rules.py       every business value, once
    gold.py        the queries on gold scct
    demo.py        made-up data when no warehouse is configured
    engine.py      which orders count, closing stock, alerts
    scenario.py    applies a what-if
    service.py     the use cases behind the routes
frontend/src/
  features/shell/      top bar, search, scope bar, assumptions, data freshness
  features/attention/  the worklist: what needs attention, most urgent first
  features/item/       one country and material, the what-if panel, the editable table
  features/explore/    everything in scope as one table
```

The frontend features share only what sits in `src/lib`, `src/components` and `src/hooks`, and meet in `src/app/app.tsx`.

### Rules are set once, in `rules.py`

Every threshold, grouping and default of the projection is a constant in `backend/src/app/features/projection/rules.py`: the finished-goods pattern, the 45-day stock window, the 60-day stale limit, order status and stock groupings, the alert rules, horizon bounds, the standard view and cache lifetimes. The engine, the queries (as named parameters), the request bounds and the API read them from there.

The frontend holds no copy. `GET /api/v1/projection/context` returns the rule set and the standard view, and texts such as "for 2+ weeks" are written from what it returns. Changing a rule is a change to one file.

### The logic is the Streamlit app's, reproduced

The queries in `gold.py` are the Streamlit app's, statement for statement, and `engine.py` ports its projection one item at a time:

- Scope: finished goods, country by material.
- Closing stock = unrestricted stock of the latest realised count + cumulative (counted order supply + purchase requisitions, when counted − demand).
- Demand = effective daily demand × days left in the period, or the remaining forecast.
- An order is not supply when its batch is already in stock, when it was completed on or before the stock count, when it is open and more than 60 days overdue, or when its status group is not selected. Unconfirmed orders are not selected by default.
- Alerts per week: stockout (closing stock under one day of average daily demand); days on hand under half the policy minimum for two weeks; under the minimum for three; over the maximum for four. A month shows its worst week.

None of these rules has been confirmed by a business owner. They are reproduced so that the two apps agree, not because they are settled.

### Data access

- Queries run as the signed-in user, with the token Databricks Apps forward in `X-Forwarded-Access-Token`, and fall back to the app service principal when no token arrives or the user's query fails. This is what the Streamlit app did.
- The access check is the exception: the countries a caller may see are read with the caller's own token only (`scct.rls_country`, then the row-filtered tables), never as the service principal. Every row of another country is dropped again in the app.
- Loads are cached per caller: stock, orders, policy and forecast for 30 minutes, dimensions for 60, access for 15. "Reload now" drops the cache.
- Every query is tagged `stock-projection-app`, so usage can be read from `system.query.history`.
- Without `APP_WAREHOUSE_ID` the app serves generated demo data and says so on every screen. This is the state in local development and in tests.

### A what-if is never stored

A what-if lives in the browser session. The frontend sends it with each request for an item, the backend projects it and stores nothing. Live data and other users are never affected.

### Read endpoints take a body

Overview, item, explore and search take the scope, the assumptions and the what-if as a JSON body, so they are `POST`. The client generator offers `POST` operations as mutations; `frontend/src/lib/projection-api.ts` wraps them as queries, still through the generated client.

### Look

The app follows the Novo brand identity of 2026 (Lasting Blue, Now Turquoise, the secondary and data palettes), read from the public brand site. Colours are tokens in `frontend/src/app/app.css`; the alert colours are one set of tokens used by icons, week strips, table cells and the chart. Every alert also has its own icon shape, because two of the brand's warm data colours cannot be told apart by colour-blind readers.

## What differs from the Streamlit app

- The landing page is a worklist of items that need attention, not the full matrix.
- The top-bar settings sit in one "Assumptions" panel, closed by default.
- An item's what-if adds two things the Streamlit app did not have: demand typed for a single week, and counting a left-out order from the table. Changing an order's quantity is not offered; its arrival and whether it counts are.
- Explore shows one figure at a time and groups by one dimension.
- Not rebuilt: the "All orders" tab across the whole scope, the full key-figure list (stock by type other than unrestricted, supply by status group, SSA %, stock out %), the stock-out date window filter, and filters other than brand and region in the scope bar. The API accepts every dimension as a filter; the screens do not offer them yet.
- The Excel export has two sheets (Settings, Projection), not four.

## Not verified

No request was made to Databricks while this was built. Everything below needs the first real deployment:

- **The queries.** They are the Streamlit app's text with rule values moved into named parameters (`date_sub(current_date(), :window)`, `add_months(current_date(), :months_back)`, `rlike :fg`). That the warehouse accepts parameters in those positions was not tried.
- **Result size.** Without pyarrow the connector reads results inline, without cloud fetch. The Streamlit app had pyarrow. If the order book is slow to load, add the connector's `pyarrow` extra under a new ADR.
- **User authorization.** The Databricks app needs the `sql` user-authorization scope for the forwarded token to run queries, and its service principal needs the warehouse and `SELECT` on the gold tables.
- **The warehouse id** in `backend/app.yaml` is the one the Streamlit app's `app.yaml` named.
- **The order date.** The Streamlit app describes order supply as arriving on the best expected affiliate availability date but reads `FK_date`. This app reads `FK_date` too; which date is right is an open question for the owner of the rules.
- **The typeface.** "Novo" is proprietary. The page names it first and loads Figtree from Google Fonts as a stand-in; a deployment that may not call Google needs the licensed font files instead.
- Everything [ADR-0003](0003-databricks-apps.md) lists as not verified still holds.

## Consequences

- The app is no longer stateless towards Databricks: a deployment needs a warehouse, a scope and grants, and a failure to read gold is a `502` the frontend reports plainly.
- The projection logic exists once, in Python. The frontend draws what the API returns and holds no business rule, so a rule change cannot leave the two sides disagreeing.
- Every edit in a what-if is a request. With demo data it answers in milliseconds; on Databricks it costs one projection of one item, from cached data.
- This repository holds the client's table names and warehouse id. It must have its own private remote; the `upstream` remote is the public-facing skeleton and its push URL is disabled.
