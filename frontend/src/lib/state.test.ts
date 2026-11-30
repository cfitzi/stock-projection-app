import { describe, expect, it } from "vitest";

import { statusDescription, statusLabel } from "@/lib/status";
import { readFlag, writeFlag } from "@/lib/storage";
import {
  changedAssumptions,
  filterValue,
  standardView,
  toQuery,
  withFilter,
  withStandardAssumptions,
} from "@/lib/view";
import { isActive, itemKey, NO_WHAT_IF, toScenario } from "@/lib/what-if";
import { context, GERMANY } from "@/testing/api";

describe("status", () => {
  it("names an alert and explains it from the rules in force", () => {
    const rules = { ...context().rules, critical_weeks: 5, critical_share: 0.25 };

    expect(statusLabel(4)).toBe("Stockout");
    expect(statusLabel(9)).toBe("Unknown");
    expect(statusDescription(3, rules)).toBe("Under 25% of the minimum days on hand for 5+ weeks");
    expect(statusDescription(4, rules)).toBe("Projected stock falls under 1 day of demand");
    expect(statusDescription(9, rules)).toBe("");
  });
});

describe("view", () => {
  it("starts from the standard the API states and turns into a request", () => {
    const view = standardView(context());

    expect(toQuery(view)).toEqual({
      scope: { filters: { region: ["Region EUCAN"], brand: ["Wegovy"] }, weeks: 26 },
      assumptions: {
        uom: "u1",
        demand_basis: "policy",
        statuses: ["In transit (50)", "Completed (50)"],
        include_purchase_reqs: true,
        forecast_version: "OMP-202611-local",
        forecast_strategy: "Base",
      },
    });
    expect(changedAssumptions(view, context())).toBe(0);
  });

  it("counts the assumptions that differ and can put them back", () => {
    const standard = context();
    const changed = {
      ...standardView(standard),
      uom: "u3" as const,
      statuses: ["In transit (50)"],
      weeks: 13,
    };

    expect(changedAssumptions(changed, standard)).toBe(2);
    expect(withStandardAssumptions(changed, standard)).toMatchObject({ uom: "u1", weeks: 13 });
  });

  it("sets and clears a filter", () => {
    const view = standardView(context());

    expect(filterValue(view, "brand")).toBe("Wegovy");
    expect(filterValue(withFilter(view, "brand", null), "brand")).toBeNull();
    expect(filterValue(withFilter(view, "country", "Germany"), "country")).toBe("Germany");
  });

  it("copes with no forecast version on offer", () => {
    const view = standardView(context({ versions: [] }));

    expect(view.version).toBeNull();
    expect(toQuery(view).assumptions?.forecast_version).toBeNull();
  });
});

describe("what-if", () => {
  it("is nothing to send until something is changed", () => {
    expect(isActive(NO_WHAT_IF)).toBe(false);
    expect(toScenario(NO_WHAT_IF)).toBeNull();
    expect(itemKey(GERMANY)).toBe("DE|7001026");
  });

  it("turns into the scenario the API takes", () => {
    const whatIf = {
      ...NO_WHAT_IF,
      demandPct: 10,
      orders: { o2: { include: true }, o1: { arrivalDate: "2026-12-02" } },
      added: [{ week: "2026-12-07", qty: 5000 }],
      supplyDelta: { "2026-12-14": -2000 },
      demand: { "2026-12-21": 30000 },
    };

    expect(toScenario(whatIf)).toEqual({
      demand_pct: 10,
      statuses: null,
      orders: [
        { key: "o2", include: true, arrival_date: null },
        { key: "o1", include: null, arrival_date: "2026-12-02" },
      ],
      supply: [
        { week: "2026-12-07", qty: 5000 },
        { week: "2026-12-14", qty: -2000 },
      ],
      demand: [{ week: "2026-12-21", qty: 30000 }],
    });
    expect(isActive({ ...NO_WHAT_IF, statuses: [] })).toBe(true);
  });
});

describe("storage", () => {
  it("remembers a flag in this browser", () => {
    expect(readFlag("seen")).toBe(false);

    writeFlag("seen");

    expect(readFlag("seen")).toBe(true);
  });
});
