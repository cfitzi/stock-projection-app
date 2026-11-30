import type { ItemView } from "@/client/types.gen";
import {
  clearDemand,
  clearSupply,
  removeAdded,
  resetOrder,
  setDemandPct,
  toggleStatus,
} from "@/features/item/lib/edit";
import { at, compact, dayLabel } from "@/lib/format";
import type { WhatIf } from "@/lib/what-if";

/** One change of a what-if, in words, with the way to take it back. */
export interface Change {
  id: string;
  text: string;
  undo: (whatIf: WhatIf) => WhatIf;
}

const MINUS = "−";

function demandChange(whatIf: WhatIf): Change[] {
  if (whatIf.demandPct === 0) {
    return [];
  }
  const sign = whatIf.demandPct > 0 ? "+" : MINUS;
  return [
    {
      id: "demand-pct",
      text: `Demand ${sign}${String(Math.abs(whatIf.demandPct))}%`,
      undo: (w) => setDemandPct(w, 0),
    },
  ];
}

function statusChanges(whatIf: WhatIf, live: readonly string[]): Change[] {
  const counted = whatIf.statuses ?? live;
  const names = [...new Set([...live, ...counted])];
  return names
    .filter((name) => live.includes(name) !== counted.includes(name))
    .map((name) => ({
      id: `status-${name}`,
      text: `${counted.includes(name) ? "Counting" : "Stopped counting"} ${name} orders`,
      undo: (w: WhatIf) => toggleStatus(w, name, live),
    }));
}

function orderChanges(whatIf: WhatIf, item: ItemView): Change[] {
  return item.orders.flatMap((order) => {
    const change = whatIf.orders[order.key];
    const changes: Change[] = [];
    if (change?.arrivalDate !== undefined) {
      const from = dayLabel(order.arrival_date);
      changes.push({
        id: `move-${order.key}`,
        text: `Order ${order.order_id} moved from ${from} to ${dayLabel(change.arrivalDate)}`,
        undo: (w) => resetOrder(w, order.key, "arrivalDate"),
      });
    }
    if (change?.include !== undefined) {
      changes.push({
        id: `count-${order.key}`,
        text: `Order ${order.order_id} ${change.include ? "counted" : "left out"}`,
        undo: (w) => resetOrder(w, order.key, "include"),
      });
    }
    return changes;
  });
}

function addedChanges(whatIf: WhatIf): Change[] {
  return whatIf.added.map((entry, index) => ({
    id: `added-${String(index)}`,
    text: `Added ${compact(entry.qty)} in the week of ${dayLabel(entry.week)}`,
    undo: (w: WhatIf) => removeAdded(w, index),
  }));
}

/** Neighbouring weeks with the same typed demand read as one change. */
function typedDemandChanges(whatIf: WhatIf, weeks: readonly string[]): Change[] {
  const changes: Change[] = [];
  let run: string[] = [];
  const close = (): void => {
    if (run.length === 0) {
      return;
    }
    const covered = run;
    const value = compact(whatIf.demand[at(covered, 0)] ?? 0);
    const first = dayLabel(at(covered, 0));
    const text =
      covered.length === 1
        ? `Demand in the week of ${first} set to ${value}`
        : `Demand set to ${value} from ${first} to ${dayLabel(at(covered, covered.length - 1))}`;
    changes.push({ id: `typed-demand-${first}`, text, undo: (w) => clearDemand(w, covered) });
    run = [];
  };
  for (const week of weeks) {
    const value = whatIf.demand[week];
    const previous = run.length > 0 ? whatIf.demand[at(run, 0)] : value;
    if (value === undefined || Math.round(value) !== Math.round(previous ?? value)) {
      close();
    }
    if (value !== undefined) {
      run.push(week);
    }
  }
  close();
  return changes;
}

function typedSupplyChanges(whatIf: WhatIf): Change[] {
  return Object.entries(whatIf.supplyDelta)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([week, delta]) => ({
      id: `typed-supply-${week}`,
      text: `Supply in the week of ${dayLabel(week)} ${delta > 0 ? "raised" : "lowered"} by ${compact(Math.abs(delta))}`,
      undo: (w: WhatIf) => clearSupply(w, week),
    }));
}

/** Lists what a what-if changes, in the order the panel offers the changes. */
export function listChanges(whatIf: WhatIf, item: ItemView, live: readonly string[]): Change[] {
  return [
    ...demandChange(whatIf),
    ...statusChanges(whatIf, live),
    ...orderChanges(whatIf, item),
    ...addedChanges(whatIf),
    ...typedDemandChanges(whatIf, item.weeks),
    ...typedSupplyChanges(whatIf),
  ];
}
