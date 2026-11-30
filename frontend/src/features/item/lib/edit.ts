import type { ItemView, OrderView } from "@/client/types.gen";
import { addDays, at, weekIndex } from "@/lib/format";
import type { OrderChange, WhatIf } from "@/lib/what-if";

// Every way a planner can change a what-if. Each function returns a new
// what-if and never keeps a change that puts a value back to live data.

const DAYS_PER_WEEK = 7;
const SAME = 0.5;

function without<T>(map: Record<string, T>, key: string): Record<string, T> {
  return Object.fromEntries(Object.entries(map).filter(([name]) => name !== key));
}

function withOrder(whatIf: WhatIf, key: string, change: OrderChange): WhatIf {
  const empty = change.include === undefined && change.arrivalDate === undefined;
  const orders = empty ? without(whatIf.orders, key) : { ...whatIf.orders, [key]: change };
  return { ...whatIf, orders };
}

function sameSet(left: readonly string[], right: readonly string[]): boolean {
  return [...left].sort().join("|") === [...right].sort().join("|");
}

/** Changes demand in every week by a percentage. */
export function setDemandPct(whatIf: WhatIf, demandPct: number): WhatIf {
  return { ...whatIf, demandPct };
}

/** Counts, or stops counting, the orders of one status group. */
export function toggleStatus(whatIf: WhatIf, name: string, live: readonly string[]): WhatIf {
  const now = whatIf.statuses ?? live;
  const next = now.includes(name) ? now.filter((status) => status !== name) : [...now, name];
  return { ...whatIf, statuses: sameSet(next, live) ? null : next };
}

function omit(change: OrderChange | undefined, part: keyof OrderChange): OrderChange {
  const rest = { ...change };
  // The property is removed, not set to undefined: an absent part means "as live data".
  Reflect.deleteProperty(rest, part);
  return rest;
}

/** Counts one order, or leaves it out. */
export function setOrderCounted(whatIf: WhatIf, order: OrderView, counted: boolean): WhatIf {
  const rest = omit(whatIf.orders[order.key], "include");
  // With the status groups untouched, an order set back to how live data
  // counts it is no change at all.
  const asLive = whatIf.statuses === null && counted === order.counted;
  return withOrder(whatIf, order.key, asLive ? rest : { ...rest, include: counted });
}

/** When one order arrives in the what-if. Read from the what-if itself, not from the last answer. */
export function arrivalOf(whatIf: WhatIf, order: OrderView): string {
  return whatIf.orders[order.key]?.arrivalDate ?? order.arrival_date;
}

/** Moves one order's arrival by a number of weeks. */
export function moveOrder(whatIf: WhatIf, order: OrderView, weeks: number): WhatIf {
  const arrivalDate = addDays(arrivalOf(whatIf, order), weeks * DAYS_PER_WEEK);
  const rest = omit(whatIf.orders[order.key], "arrivalDate");
  const change = arrivalDate === order.arrival_date ? rest : { ...rest, arrivalDate };
  return withOrder(whatIf, order.key, change);
}

/** Adds supply that is not an order yet. */
export function addSupply(whatIf: WhatIf, week: string, qty: number): WhatIf {
  return { ...whatIf, added: [...whatIf.added, { week, qty }] };
}

/** Sets the demand of one week to what was typed; `null` puts live demand back. */
export function typeDemand(whatIf: WhatIf, week: string, value: number | null): WhatIf {
  const demand =
    value === null ? without(whatIf.demand, week) : { ...whatIf.demand, [week]: value };
  return { ...whatIf, demand };
}

/**
 * Sets the supply of one week to what was typed.
 *
 * The what-if keeps the difference to the supply the orders bring, so a typed
 * figure stays a plus or minus on top of whatever the orders later become.
 */
export function typeSupply(
  whatIf: WhatIf,
  week: string,
  value: number | null,
  shown: number,
): WhatIf {
  const fromOrders = shown - (whatIf.supplyDelta[week] ?? 0);
  const delta = (value ?? fromOrders) - fromOrders;
  const supplyDelta =
    Math.abs(delta) < SAME
      ? without(whatIf.supplyDelta, week)
      : { ...whatIf.supplyDelta, [week]: delta };
  return { ...whatIf, supplyDelta };
}

/** Counts every order that arrives in a week and is not counted yet. */
export function countWeek(whatIf: WhatIf, item: ItemView, index: number): WhatIf {
  return item.orders
    .filter((o) => !o.what_if_counted && weekIndex(item.weeks, o.what_if_arrival_date) === index)
    .reduce((result, order) => setOrderCounted(result, order, true), whatIf);
}

/** Uses the demand typed for one week in every later week as well. */
export function fillDemand(whatIf: WhatIf, weeks: readonly string[], from: number): WhatIf {
  const value = whatIf.demand[at(weeks, from)];
  if (value === undefined) {
    return whatIf;
  }
  const later = Object.fromEntries(weeks.slice(from + 1).map((week) => [week, value]));
  return { ...whatIf, demand: { ...whatIf.demand, ...later } };
}

/** Puts one part of an order's change back to live data. */
export function resetOrder(whatIf: WhatIf, key: string, part: keyof OrderChange): WhatIf {
  return withOrder(whatIf, key, omit(whatIf.orders[key], part));
}

/** Removes the typed demand of a run of weeks. */
export function clearDemand(whatIf: WhatIf, weeks: readonly string[]): WhatIf {
  return weeks.reduce((result, week) => typeDemand(result, week, null), whatIf);
}

/** Removes the typed supply of one week. */
export function clearSupply(whatIf: WhatIf, week: string): WhatIf {
  return { ...whatIf, supplyDelta: without(whatIf.supplyDelta, week) };
}

/** Removes one entry of supply added in the panel. */
export function removeAdded(whatIf: WhatIf, index: number): WhatIf {
  return { ...whatIf, added: whatIf.added.filter((_entry, position) => position !== index) };
}
