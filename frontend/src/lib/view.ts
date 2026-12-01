import type {
  ProjectionContext,
  ProjectionQuery,
  StandardView,
  VersionOption,
} from "@/client/types.gen";
import { sameMembers } from "@/lib/collections";

/** What the planner is looking at: the scope, the horizon and the assumptions. */
export interface ViewState extends StandardView {
  /** The forecast version in use; `null` when none is on offer. */
  version: VersionOption | null;
}

/** The view the app opens on, as the API states it. */
export function standardView(context: ProjectionContext): ViewState {
  return { ...context.standard, version: context.versions[0] ?? null };
}

/** The request body every projection endpoint takes for a view. */
export function toQuery(view: ViewState): ProjectionQuery {
  return {
    scope: { filters: view.filters, weeks: view.weeks },
    assumptions: {
      uom: view.uom,
      demand_basis: view.demand_basis,
      statuses: view.statuses,
      include_purchase_reqs: view.include_purchase_reqs,
      forecast_version: view.version?.version ?? null,
      forecast_strategy: view.version?.strategy ?? null,
    },
  };
}

/** How many assumptions differ from the standard ones. */
export function changedAssumptions(view: ViewState, context: ProjectionContext): number {
  const standard = standardView(context);
  const same = [
    view.uom === standard.uom,
    view.demand_basis === standard.demand_basis,
    view.include_purchase_reqs === standard.include_purchase_reqs,
    view.version?.version === standard.version?.version &&
      view.version?.strategy === standard.version?.strategy,
    sameMembers(view.statuses, standard.statuses),
  ];
  return same.filter((match) => !match).length;
}

/** The view with only its assumptions set back to standard; the scope stays. */
export function withStandardAssumptions(view: ViewState, context: ProjectionContext): ViewState {
  return { ...standardView(context), filters: view.filters, weeks: view.weeks };
}

/** The single value a filter is set to, or `null` when it lets everything through. */
export function filterValue(view: ViewState, dimension: string): string | null {
  return view.filters[dimension]?.[0] ?? null;
}

/** The view with one filter set to a single value, or cleared. */
export function withFilter(view: ViewState, dimension: string, value: string | null): ViewState {
  const filters = { ...view.filters, [dimension]: value === null ? [] : [value] };
  return { ...view, filters };
}
