import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "@/app/app";
import type { ProjectionQuery } from "@/client/types.gen";
import { bodies, context, stubApi } from "@/testing/api";

async function openApp(handlers: Parameters<typeof stubApi>[0] = {}) {
  const calls = stubApi(handlers);
  render(<App />);
  await screen.findByRole("heading", { name: "2 of 5 items need attention" });
  return calls;
}

describe("App", () => {
  it("opens on what needs attention, in the standard view", async () => {
    const calls = await openApp();

    expect(screen.getByRole("button", { name: "Needs attention 2" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Brand: Wegovy" })).toBeInTheDocument();
    expect(screen.getByText("New here? It takes three steps")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Data read 08:40" })).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(bodies<ProjectionQuery>(calls, "projection/overview")[0]?.scope).toEqual({
      filters: { region: ["Region EUCAN"], brand: ["Wegovy"] },
      weeks: 26,
    });
  });

  it("opens an item, steps to the next one and comes back", async () => {
    await openApp();

    fireEvent.click(screen.getByRole("button", { name: /Germany · Wegovy 1 mg/ }));
    expect(
      await screen.findByRole("heading", { name: "Germany · Wegovy 1 mg FlexTouch" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/1 of 2/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Previous item" }));
    expect(await screen.findByText(/2 of 2/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Needs attention" }));
    expect(
      await screen.findByRole("heading", { name: "2 of 5 items need attention" }),
    ).toBeInTheDocument();
  });

  it("keeps a what-if for the session and marks its item in the list", async () => {
    await openApp();
    fireEvent.click(screen.getByRole("button", { name: /Germany · Wegovy 1 mg/ }));
    fireEvent.click(await screen.findByRole("button", { name: "Try a what-if" }));
    fireEvent.change(screen.getByRole("slider"), { target: { value: "10" } });
    await screen.findByText("Demand +10%");

    fireEvent.click(screen.getByRole("button", { name: "Needs attention 2" }));

    const row = await screen.findByRole("button", { name: /Germany · Wegovy 1 mg/ });
    expect(within(row).getByText("What-if open")).toBeInTheDocument();
    fireEvent.click(row);
    expect(await screen.findByText("Demand +10%")).toBeInTheDocument();
  });

  it("goes to explore and opens an item from there", async () => {
    await openApp();

    fireEvent.click(screen.getByRole("button", { name: "Explore all" }));
    fireEvent.click(await screen.findByRole("button", { name: "Wegovy 2.4 mg FlexTouch" }));

    expect(
      await screen.findByRole("heading", { name: "Germany · Wegovy 1 mg FlexTouch" }),
    ).toBeInTheDocument();
  });

  it("asks again when the scope changes, and finds items by search", async () => {
    const calls = await openApp();

    fireEvent.click(screen.getByRole("button", { name: "Horizon: 26 weeks" }));
    fireEvent.click(screen.getByRole("button", { name: "13 weeks" }));
    await screen.findByRole("button", { name: "Horizon: 13 weeks" });
    expect(bodies<ProjectionQuery>(calls, "projection/overview").at(-1)?.scope?.weeks).toBe(13);

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "germ" } });
    fireEvent.click(await screen.findByRole("button", { name: /Material 7001026/ }));
    expect(
      await screen.findByRole("heading", { name: "Germany · Wegovy 1 mg FlexTouch" }),
    ).toBeInTheDocument();
  });

  it("remembers that the first-visit steps were dismissed", async () => {
    await openApp();

    fireEvent.click(screen.getByRole("button", { name: "Got it" }));

    expect(screen.queryByText("New here? It takes three steps")).not.toBeInTheDocument();
    expect(window.localStorage.getItem("stock-projection.coach-seen")).toBe("1");
  });

  it("says plainly when it shows demo data", async () => {
    await openApp({ "projection/context": () => context({ data_source: "demo" }) });

    expect(screen.getByRole("note")).toHaveTextContent(
      "Demo data. Not connected to the gold layer.",
    );
    expect(screen.getByRole("button", { name: "Demo data" })).toBeInTheDocument();
  });

  it("shows the API status in the freshness popover", async () => {
    await openApp();

    fireEvent.click(screen.getByRole("button", { name: "Data read 08:40" }));

    expect(await screen.findByText("API is up, version 1.2.3.")).toBeInTheDocument();
  });
});

// These tests name the text they expect rather than the one status or alert on
// the page: a feature scaffolded into the shell brings a status of its own.
describe("App when it cannot open", () => {
  it("waits for the context", () => {
    stubApi({ "projection/context": () => new Promise(() => undefined) });
    render(<App />);

    expect(screen.getByText("Opening Stock Projection…")).toHaveAttribute("role", "status");
  });

  it("explains a failed access check without the raw response", async () => {
    stubApi({ "projection/context": () => new Response("rls exploded", { status: 403 }) });
    render(<App />);

    const heading = await screen.findByRole("heading", {
      name: "Stock Projection could not be opened",
    });
    expect(heading.parentElement).toHaveAttribute("role", "alert");
    expect(heading.parentElement).not.toHaveTextContent("rls exploded");
  });

  it("tells a planner without countries whom to ask", async () => {
    const access = { ...context().access, countries: 0 };
    stubApi({ "projection/context": () => context({ access }) });
    render(<App />);

    const heading = await screen.findByRole("heading", {
      name: "You do not have access to any countries yet",
    });
    expect(heading.parentElement).toHaveTextContent(
      "Ask the SCCT data owners to add you to the user-access list.",
    );
  });
});
