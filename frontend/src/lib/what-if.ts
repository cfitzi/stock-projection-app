import type { Scenario } from "@/client/types.gen";

/** A change to one order in a what-if. */
export interface OrderChange {
  include?: boolean;
  arrivalDate?: string;
}

/**
 * A planner's what-if for one item. It lives in this browser session only:
 * nothing here is ever stored, and live data is never changed.
 */
export interface WhatIf {
  /** Change of demand in percent, in every week. */
  demandPct: number;
  /** Status groups that count as supply; `null` keeps the assumptions' set. */
  statuses: string[] | null;
  /** Changes to single orders, by order key. */
  orders: Record<string, OrderChange>;
  /** Supply added in the panel. */
  added: { week: string; qty: number }[];
  /** Supply typed in the table, as a difference to the orders of that week. */
  supplyDelta: Record<string, number>;
  /** Demand typed in the table, by week. */
  demand: Record<string, number>;
}

export const NO_WHAT_IF: WhatIf = {
  demandPct: 0,
  statuses: null,
  orders: {},
  added: [],
  supplyDelta: {},
  demand: {},
};

/** Tells whether a what-if changes anything. */
export function isActive(whatIf: WhatIf): boolean {
  return (
    whatIf.demandPct !== 0 ||
    whatIf.statuses !== null ||
    whatIf.added.length > 0 ||
    [whatIf.orders, whatIf.supplyDelta, whatIf.demand].some((map) => Object.keys(map).length > 0)
  );
}

function weekQuantities(map: Record<string, number>): { week: string; qty: number }[] {
  return Object.entries(map).map(([week, qty]) => ({ week, qty }));
}

/** The what-if as the API takes it, or `null` when nothing is changed. */
export function toScenario(whatIf: WhatIf): Scenario | null {
  if (!isActive(whatIf)) {
    return null;
  }
  return {
    demand_pct: whatIf.demandPct,
    statuses: whatIf.statuses,
    orders: Object.entries(whatIf.orders).map(([key, change]) => ({
      key,
      include: change.include ?? null,
      arrival_date: change.arrivalDate ?? null,
    })),
    supply: [...whatIf.added, ...weekQuantities(whatIf.supplyDelta)],
    demand: weekQuantities(whatIf.demand),
  };
}

/** The key a what-if is kept under: one per country and material. */
export function itemKey(item: { country_id: string; material_id: string }): string {
  return `${item.country_id}|${item.material_id}`;
}
