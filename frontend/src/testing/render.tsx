import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";

import { AlertsContext } from "@/hooks/use-alerts";
import { alertBook } from "@/lib/status";
import { ALERTS } from "@/testing/api";

/**
 * Renders a component that reads from the API, with retries off so failures
 * show at once, below the alerts the test API states, as the app shell does.
 */
export function renderWithApi(ui: ReactElement): RenderResult {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AlertsContext value={alertBook(ALERTS)}>{ui}</AlertsContext>
    </QueryClientProvider>,
  );
}
