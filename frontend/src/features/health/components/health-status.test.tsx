import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { HealthStatus } from "@/features/health/components/health-status";

function renderHealthStatus(): void {
  // Retries off: a failing request should surface at once, not after backoff.
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <HealthStatus />
    </QueryClientProvider>,
  );
}

function requestedUrl(fetchMock: ReturnType<typeof vi.fn>): string {
  const request: unknown = fetchMock.mock.calls[0]?.[0];
  if (!(request instanceof Request)) {
    throw new Error("expected the client to call fetch with a Request");
  }
  return new URL(request.url).pathname;
}

describe("HealthStatus", () => {
  it("shows a pending message until the API answers", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>(() => undefined)),
    );

    renderHealthStatus();

    expect(screen.getByRole("status")).toHaveTextContent("Checking the API…");
  });

  it("shows the version reported by the health endpoint", async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(Response.json({ status: "ok", version: "1.2.3" })),
    );
    vi.stubGlobal("fetch", fetchMock);

    renderHealthStatus();

    expect(await screen.findByText("API is up, version 1.2.3.")).toBeInTheDocument();
    expect(requestedUrl(fetchMock)).toBe("/api/v1/health");
  });

  it("reports an outage when the API answers with a server error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve(new Response("upstream exploded", { status: 500 }))),
    );

    renderHealthStatus();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The API is not responding.");
    expect(alert).not.toHaveTextContent("upstream exploded");
  });

  it("reports an outage when the network request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))),
    );

    renderHealthStatus();

    expect(await screen.findByRole("alert")).toHaveTextContent("The API is not responding.");
  });
});
