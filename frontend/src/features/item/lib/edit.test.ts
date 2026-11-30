import { describe, expect, it } from "vitest";

import { listChanges } from "@/features/item/lib/changes";
import {
  addSupply,
  countWeek,
  fillDemand,
  moveOrder,
  setDemandPct,
  setOrderCounted,
  toggleStatus,
  typeDemand,
  typeSupply,
} from "@/features/item/lib/edit";
import { at } from "@/lib/format";
import { NO_WHAT_IF, type WhatIf } from "@/lib/what-if";
import { itemView, STANDARD_STATUSES, UNCONFIRMED, WEEKS } from "@/testing/api";

const ITEM = itemView({ country_id: "DE", material_id: "7001026" });
const CONFIRMED = at(ITEM.orders, 0);
const OPEN = at(ITEM.orders, 1);

function texts(whatIf: WhatIf): string[] {
  return listChanges(whatIf, ITEM, STANDARD_STATUSES).map((change) => change.text);
}

/** Applies every change's undo and returns what is left. */
function undone(whatIf: WhatIf): WhatIf {
  return listChanges(whatIf, ITEM, STANDARD_STATUSES).reduce(
    (result, change) => change.undo(result),
    whatIf,
  );
}

describe("editing a what-if", () => {
  it("changes demand in every week", () => {
    const whatIf = setDemandPct(NO_WHAT_IF, -15);

    expect(texts(whatIf)).toEqual(["Demand −15%"]);
    expect(texts(setDemandPct(NO_WHAT_IF, 20))).toEqual(["Demand +20%"]);
    expect(undone(whatIf)).toEqual(NO_WHAT_IF);
  });

  it("counts another status group, and is no change once put back", () => {
    const counting = toggleStatus(NO_WHAT_IF, UNCONFIRMED, STANDARD_STATUSES);
    const dropped = toggleStatus(counting, "In transit (50)", STANDARD_STATUSES);

    expect(texts(dropped)).toEqual([
      "Stopped counting In transit (50) orders",
      `Counting ${UNCONFIRMED} orders`,
    ]);
    expect(toggleStatus(counting, UNCONFIRMED, STANDARD_STATUSES).statuses).toBeNull();
    expect(undone(dropped)).toEqual(NO_WHAT_IF);
  });

  it("counts a single order or leaves it out", () => {
    const counted = setOrderCounted(NO_WHAT_IF, OPEN, true);
    const left = setOrderCounted(NO_WHAT_IF, CONFIRMED, false);

    expect(texts(counted)).toEqual(["Order 4500101 counted"]);
    expect(texts(left)).toEqual(["Order 4500100 left out"]);
    expect(setOrderCounted(counted, OPEN, false)).toEqual(NO_WHAT_IF);
    expect(undone(left)).toEqual(NO_WHAT_IF);
  });

  it("keeps a single order's choice once the status groups are changed", () => {
    const counting = toggleStatus(NO_WHAT_IF, UNCONFIRMED, STANDARD_STATUSES);

    expect(setOrderCounted(counting, OPEN, false).orders).toEqual({ o2: { include: false } });
  });

  it("moves an order by weeks, and moving it back is no change", () => {
    const earlier = moveOrder(NO_WHAT_IF, CONFIRMED, -1);

    expect(texts(earlier)).toEqual(["Order 4500100 moved from 9 Dec to 2 Dec"]);
    expect(texts(moveOrder(earlier, CONFIRMED, -1))).toEqual([
      "Order 4500100 moved from 9 Dec to 25 Nov",
    ]);
    expect(moveOrder(earlier, CONFIRMED, 1)).toEqual(NO_WHAT_IF);
    expect(undone(setOrderCounted(earlier, CONFIRMED, false))).toEqual(NO_WHAT_IF);
  });

  it("adds supply that is not an order yet", () => {
    const whatIf = addSupply(addSupply(NO_WHAT_IF, at(WEEKS, 1), 40000), at(WEEKS, 2), 5000);

    expect(texts(whatIf)).toEqual([
      "Added 40k in the week of 7 Dec",
      "Added 5k in the week of 14 Dec",
    ]);
    expect(listChanges(whatIf, ITEM, STANDARD_STATUSES)[0]?.undo(whatIf).added).toEqual([
      { week: at(WEEKS, 2), qty: 5000 },
    ]);
  });

  it("reads neighbouring weeks with the same typed demand as one change", () => {
    const one = typeDemand(NO_WHAT_IF, at(WEEKS, 0), 30000);
    const filled = fillDemand(typeDemand(one, at(WEEKS, 1), 28000), WEEKS, 1);

    expect(texts(one)).toEqual(["Demand in the week of 30 Nov set to 30k"]);
    expect(texts(filled)).toEqual([
      "Demand in the week of 30 Nov set to 30k",
      "Demand set to 28k from 7 Dec to 21 Dec",
    ]);
    expect(undone(filled)).toEqual(NO_WHAT_IF);
    expect(typeDemand(one, at(WEEKS, 0), null)).toEqual(NO_WHAT_IF);
    expect(fillDemand(NO_WHAT_IF, WEEKS, 1)).toEqual(NO_WHAT_IF);
  });

  it("keeps typed supply as a difference to what the orders bring", () => {
    const raised = typeSupply(NO_WHAT_IF, at(WEEKS, 1), 45000, 30000);
    const lowered = typeSupply(raised, at(WEEKS, 1), 20000, 45000);

    expect(raised.supplyDelta).toEqual({ [at(WEEKS, 1)]: 15000 });
    expect(texts(raised)).toEqual(["Supply in the week of 7 Dec raised by 15k"]);
    expect(texts(lowered)).toEqual(["Supply in the week of 7 Dec lowered by 10k"]);
    expect(typeSupply(raised, at(WEEKS, 1), null, 45000)).toEqual(NO_WHAT_IF);
    expect(undone(lowered)).toEqual(NO_WHAT_IF);
  });

  it("counts every order of a week that is not counted yet", () => {
    expect(countWeek(NO_WHAT_IF, ITEM, 2).orders).toEqual({ o2: { include: true } });
    expect(countWeek(NO_WHAT_IF, ITEM, 0)).toEqual(NO_WHAT_IF);
  });
});
