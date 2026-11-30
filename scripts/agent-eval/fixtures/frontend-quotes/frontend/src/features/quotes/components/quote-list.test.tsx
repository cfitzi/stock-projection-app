import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { QuoteList } from "@/features/quotes/components/quote-list";

function renderQuoteList(): void {
  // Retries off: a failing request should surface at once, not after backoff.
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <QuoteList />
    </QueryClientProvider>,
  );
}

describe("QuoteList", () => {
  it("shows a pending message until the API answers", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => undefined)),
    );

    renderQuoteList();

    expect(screen.getByRole("status")).toHaveTextContent("Loading quotes…");
  });

  it("lists each quote with its author", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          Response.json([
            { id: 1, text: "First.", author: "Ada" },
            { id: 2, text: "Second.", author: "Grace" },
          ]),
        ),
      ),
    );

    renderQuoteList();

    const items = within(await screen.findByRole("list", { name: "Quotes" })).getAllByRole(
      "listitem",
    );
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("First.");
    expect(items[0]).toHaveTextContent("Ada");
  });

  it("reports a failure without showing the raw response", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response("upstream exploded", { status: 500 }))),
    );

    renderQuoteList();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The quotes could not be loaded.");
    expect(alert).not.toHaveTextContent("upstream exploded");
  });
});
