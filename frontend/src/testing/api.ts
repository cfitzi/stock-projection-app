import { vi } from "vitest";

import type {
  Alert,
  ExploreQuery,
  ExploreView,
  ItemQuery,
  ItemRef,
  ItemView,
  OrderView,
  Overview,
  Projection,
  ProjectionContext,
  Scenario,
  WeekCell,
} from "@/client/types.gen";

// A small, hand-made API for tests: four weeks, two items, one of them running
// out in the third week. Every answer is built here, so a test reads like the
// screen it checks.

export const WEEKS = ["2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21"];
export const STANDARD_STATUSES = ["In transit (50)", "Completed (50)"];
export const UNCONFIRMED = "Unconfirmed Orders (10)";
export const GERMANY: ItemRef = {
  country_id: "DE",
  material_id: "7001026",
  country: "Germany",
  material_text: "Wegovy 1 mg FlexTouch",
};
export const FRANCE: ItemRef = {
  country_id: "FR",
  material_id: "7001032",
  country: "France",
  material_text: "Wegovy 2.4 mg FlexTouch",
};

export const ALERTS: Alert[] = [
  {
    code: 0,
    key: "none",
    label: "Within range",
    description: "Inside the policy range for the whole horizon",
  },
  {
    code: 1,
    key: "above",
    label: "Above maximum",
    description: "Over the maximum days on hand for 4+ weeks",
  },
  {
    code: 2,
    key: "below",
    label: "Below minimum",
    description: "Under the minimum days on hand for 3+ weeks",
  },
  {
    code: 3,
    key: "critical",
    label: "Critically low",
    description: "Under 50% of the minimum days on hand for 2+ weeks",
  },
  {
    code: 4,
    key: "stockout",
    label: "Stockout",
    description: "Projected stock falls under 1 day of demand",
  },
];

export function context(overrides: Partial<ProjectionContext> = {}): ProjectionContext {
  return {
    data_source: "databricks",
    today: "2026-11-30",
    rules: {
      stale_days: 60,
      stock_window_days: 45,
      stockout_demand_days: 1,
      critical_share: 0.5,
      critical_weeks: 2,
      below_weeks: 3,
      above_weeks: 4,
      default_weeks: 26,
      horizon_choices: [13, 26, 52],
      min_demand_pct: -100,
      max_demand_pct: 500,
      uoms: ["u1", "u3"],
      refresh_minutes: 30,
      manual_group: "Manual adjustment",
      group_by_choices: [
        "country",
        "region",
        "sales_area",
        "brand",
        "therapy",
        "product",
        "segment",
      ],
    },
    alerts: ALERTS,
    access: {
      email: "pia.larsen@example.com",
      countries: 10,
      source: "scct.rls_country",
      querying_as: "user",
    },
    status_groups: [
      { name: UNCONFIRMED, counted_by_default: false },
      { name: "In transit (50)", counted_by_default: true },
      { name: "Completed (50)", counted_by_default: true },
    ],
    versions: [
      { version: "OMP-202611-local", strategy: "Base", label: "202611 (local) + Base" },
      { version: "OMP-202610-local", strategy: "Base", label: "202610 (local) + Base" },
    ],
    dimensions: { brand: ["Ozempic", "Wegovy"], region: ["Region EUCAN", "Region NAO"] },
    dimension_labels: {
      region: "Region",
      sales_area: "Sales area",
      country: "Country",
      therapy: "Therapy",
      brand: "Brand",
      product: "Product",
      segment: "Segment",
    },
    standard: {
      filters: { region: ["Region EUCAN"], brand: ["Wegovy"] },
      weeks: 26,
      uom: "u1",
      demand_basis: "policy",
      statuses: STANDARD_STATUSES,
      include_purchase_reqs: true,
    },
    freshness: {
      read_at: "2026-11-30T08:40:00",
      tables: [{ label: "Order book", last_altered: "2026-11-30T06:12:00" }],
    },
    ...overrides,
  };
}

export function overview(overrides: Partial<Overview> = {}): Overview {
  return {
    today: "2026-11-30",
    read_at: "2026-11-30T08:40:00",
    weeks: WEEKS,
    total_items: 5,
    counts: [3, 0, 1, 0, 1],
    latest_stock_date: "2026-11-29",
    items: [
      {
        ...GERMANY,
        worst: 4,
        first_week: 2,
        strip: [0, 2, 4, 4],
        doh_now: 13,
        min_doh: 14,
        max_doh: 42,
      },
      {
        ...FRANCE,
        worst: 2,
        first_week: 0,
        strip: [2, 2, 2, 0],
        doh_now: 9,
        min_doh: 14,
        max_doh: 42,
      },
    ],
    ...overrides,
  };
}

function cell(overrides: Partial<WeekCell>): WeekCell {
  const supply = overrides.supply ?? 0;
  const purchaseReqs = overrides.purchase_reqs ?? 0;
  return {
    closing: 0,
    supply,
    purchase_reqs: purchaseReqs,
    counted: supply + purchaseReqs,
    not_counted: 0,
    demand: 24000,
    doh: 0,
    min_doh: 14,
    max_doh: 42,
    pol_min: 48000,
    pol_max: 144000,
    status: 0,
    ...overrides,
  };
}

function projection(closing: number[], extra: Partial<WeekCell>[], headline: string): Projection {
  const statuses = closing.map((value) => (value <= 0 ? 4 : 0));
  return {
    cells: closing.map((value, week) =>
      cell({ closing: value, doh: value / 3400, status: statuses[week] ?? 0, ...extra[week] }),
    ),
    summary: {
      worst: Math.max(...statuses),
      first_week: Math.max(0, statuses.indexOf(4)),
      weeks_in_worst: statuses.filter((status) => status === 4).length,
      stockout_weeks: statuses.filter((status) => status === 4).length,
      min_closing: Math.min(...closing),
      min_closing_week: closing.indexOf(Math.min(...closing)),
      min_doh: Math.max(0, Math.min(...closing) / 3400),
      max_doh: Math.max(...closing) / 3400,
      next_supply_week: 1,
      next_supply_qty: 30000,
      headline,
      detail: "Short by up to 16k over 2 weeks, with no counted supply that recovers it.",
    },
  };
}

const BASELINE = projection(
  [46000, 52000, -16000, -40000],
  [{}, { supply: 30000, purchase_reqs: 500 }, { not_counted: 60000 }, {}],
  "Projected to run out in the week of 14 Dec",
);

function whatIfProjection(scenario: Scenario): Projection {
  const demand = scenario.demand?.[0]?.qty ?? 24000;
  return projection(
    [46000, 52000, 44000, 20000],
    [{}, { supply: 30000, purchase_reqs: 500, demand }, { supply: 60000 }, {}],
    "Within the policy range for the whole horizon",
  );
}

function order(overrides: Partial<OrderView>): OrderView {
  return {
    key: "o1",
    order_id: "4500100",
    status_group: "In transit (50)",
    status_detail: "In transit",
    from_location: "DK01",
    batch_id: null,
    qty: 30000,
    arrival_date: "2026-12-09",
    counted: true,
    reason: "",
    what_if_arrival_date: "2026-12-09",
    what_if_counted: true,
    ...overrides,
  };
}

/** The Germany item. With a scenario in the question, the answer carries a what-if. */
export function itemView(query: ItemQuery): ItemView {
  const edits = query.scenario?.orders ?? [];
  const moved = edits.find((edit) => edit.key === "o1")?.arrival_date;
  return {
    header: {
      ...GERMANY,
      unrestricted: 70000,
      stock_date: "2026-11-29",
      stock: { Unrestricted: 70000 },
    },
    weeks: WEEKS,
    purchase_reqs_counted: true,
    baseline: BASELINE,
    what_if: query.scenario ? whatIfProjection(query.scenario) : null,
    orders: [
      order({ what_if_arrival_date: moved ?? "2026-12-09" }),
      order({
        key: "o2",
        order_id: "4500101",
        status_group: UNCONFIRMED,
        qty: 60000,
        arrival_date: "2026-12-16",
        counted: false,
        reason: "Status not selected",
        what_if_arrival_date: "2026-12-16",
        what_if_counted: edits.some((edit) => edit.include === true),
      }),
    ],
  };
}

export function exploreView(query: ExploreQuery): ExploreView {
  const cells = [
    { closing: 46000, doh: 13.5, supply: 0, demand: 24000, status: 0 },
    { closing: -16000, doh: -4.7, supply: 30000, demand: 24000, status: 4 },
  ];
  const group = (name: string, item: ItemRef) => ({
    name,
    attention: 1,
    cells,
    items: [{ ...item, worst: 4, cells }],
  });
  return {
    period: query.period ?? "month",
    periods: query.period === "week" ? WEEKS.slice(0, 2) : ["2026-12-01", "2027-01-01"],
    total_items: query.only_attention ? 1 : 2,
    groups: query.only_attention
      ? [group("Germany", GERMANY)]
      : [group("France", FRANCE), group("Germany", GERMANY)],
  };
}

export interface Call {
  path: string;
  body: unknown;
}

type Handler = (body: never) => unknown;

/**
 * Stands in for the backend. Returns the list of calls made, for assertions.
 * Pass handlers to answer a path differently; a handler may return a Response.
 */
export function stubApi(handlers: Record<string, Handler> = {}): Call[] {
  const calls: Call[] = [];
  const answers: Record<string, Handler> = {
    health: () => ({ status: "ok", version: "1.2.3" }),
    "projection/context": () => context(),
    "projection/overview": () => overview(),
    "projection/item": (body: ItemQuery) => itemView(body),
    "projection/explore": (body: ExploreQuery) => exploreView(body),
    "projection/search": () => [GERMANY],
    "projection/reload": () => ({ reloaded_at: "2026-11-30T09:00:00Z" }),
    "projection/export": () =>
      new Response(new Blob(["xlsx"]), {
        headers: {
          "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        },
      }),
    ...handlers,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (request: Request) => {
      const path = new URL(request.url).pathname.replace("/api/v1/", "");
      // A request without a body, such as "reload", has nothing to parse.
      const text = await request.text();
      const body: unknown = text === "" ? null : JSON.parse(text);
      calls.push({ path, body });
      const answer = answers[path];
      if (answer === undefined) {
        return new Response("not found", { status: 404 });
      }
      const result = answer(body as never);
      return result instanceof Response ? result : Response.json(result);
    }),
  );
  return calls;
}

/** The questions asked of one path, in order. */
export function bodies<T>(calls: Call[], path: string): T[] {
  return calls.filter((call) => call.path === path).map((call) => call.body as T);
}
