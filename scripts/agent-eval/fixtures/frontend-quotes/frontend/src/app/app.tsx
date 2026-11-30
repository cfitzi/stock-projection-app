import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ReactElement, useState } from "react";

import { HealthStatus } from "@/features/health/components/health-status";
import { QuoteList } from "@/features/quotes/components/quote-list";

/** Composition root: the only place that knows which features exist. */
export function App(): ReactElement {
  // Created in state, not at module scope, so each mounted app (and each
  // test) owns its cache instead of sharing one across the process.
  const [queryClient] = useState(() => new QueryClient());

  return (
    <QueryClientProvider client={queryClient}>
      <main>
        <h1>App</h1>
        <HealthStatus />
        <QuoteList />
      </main>
    </QueryClientProvider>
  );
}
