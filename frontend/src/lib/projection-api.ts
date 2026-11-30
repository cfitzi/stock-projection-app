import { keepPreviousData, queryOptions, type UseQueryOptions } from "@tanstack/react-query";

import { readExplore, readItem, readOverview, searchItems } from "@/client/sdk.gen";
import type {
  ExploreQuery,
  ExploreView,
  ItemQuery,
  ItemRef,
  ItemView,
  Overview,
  ProjectionQuery,
  SearchQuery,
} from "@/client/types.gen";

// The read endpoints take their question as a request body, so the generator
// offers them as mutations. They are reads, so they are wrapped as queries
// here, still through the generated client: one key per question asked.
//
// Results stay fresh for a few minutes; the backend decides how long gold
// data itself is kept (rules.py), and "Reload now" invalidates everything.
const FRESH_FOR_MS = 5 * 60 * 1000;
const shared = { staleTime: FRESH_FOR_MS, placeholderData: keepPreviousData } as const;

/** The worklist for a scope and its assumptions. */
export function overviewOptions(body: ProjectionQuery): UseQueryOptions<Overview> {
  return queryOptions<Overview>({
    ...shared,
    queryKey: ["projection", "overview", body],
    queryFn: async ({ signal }) => (await readOverview({ body, signal, throwOnError: true })).data,
  });
}

/** One item, with its what-if when the body carries a scenario. */
export function itemOptions(body: ItemQuery): UseQueryOptions<ItemView> {
  return queryOptions<ItemView>({
    ...shared,
    queryKey: ["projection", "item", body],
    queryFn: async ({ signal }) => (await readItem({ body, signal, throwOnError: true })).data,
  });
}

/** Everything in scope as a table. */
export function exploreOptions(body: ExploreQuery): UseQueryOptions<ExploreView> {
  return queryOptions<ExploreView>({
    ...shared,
    queryKey: ["projection", "explore", body],
    queryFn: async ({ signal }) => (await readExplore({ body, signal, throwOnError: true })).data,
  });
}

/** Items matching a search text. */
export function searchOptions(body: SearchQuery): UseQueryOptions<ItemRef[]> {
  return queryOptions<ItemRef[]>({
    staleTime: FRESH_FOR_MS,
    queryKey: ["projection", "search", body],
    queryFn: async ({ signal }) => (await searchItems({ body, signal, throwOnError: true })).data,
  });
}
