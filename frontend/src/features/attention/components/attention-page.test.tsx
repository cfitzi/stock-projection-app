import { fireEvent, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AttentionPage } from "@/features/attention/components/attention-page";
import { standardView, toQuery } from "@/lib/view";
import { context, GERMANY, overview, stubApi } from "@/testing/api";
import { renderWithApi } from "@/testing/render";

function renderPage(options: { coach?: boolean; whatIfs?: string[] } = {}) {
  const handlers = { onOpen: vi.fn(), onExplore: vi.fn(), onDismissCoach: vi.fn() };
  renderWithApi(
    <AttentionPage
      query={toQuery(standardView(context()))}
      context={context()}
      whatIfs={new Set(options.whatIfs ?? [])}
      coach={options.coach ?? false}
      actions={<button type="button">Export to Excel</button>}
      {...handlers}
    />,
  );
  return handlers;
}

describe("AttentionPage", () => {
  it("says how many items need attention and lists them, most urgent first", async () => {
    stubApi();
    renderPage();

    expect(screen.getByRole("status")).toHaveTextContent("Projecting stock…");
    expect(
      await screen.findByRole("heading", { name: "2 of 5 items need attention" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/until the week of 21 Dec/)).toBeInTheDocument();
    const rows = screen.getAllByRole("button", { name: /Wegovy/ });
    expect(rows[0]).toHaveTextContent("Germany · Wegovy 1 mg FlexTouch");
    expect(rows[0]).toHaveTextContent("In 2 weeks");
    expect(rows[0]).toHaveTextContent("Week of 14 Dec");
    expect(rows[0]).toHaveTextContent("13 d range 14–42");
    expect(rows[1]).toHaveTextContent("This week");
    expect(
      screen.getByText("3 items stay within their policy range for the whole horizon"),
    ).toBeInTheDocument();
  });

  it("explains each alert with the rules in force", async () => {
    stubApi();
    renderPage();

    const critical = await screen.findByRole("button", { name: /Critically low/ });
    expect(critical).toHaveTextContent("Under 50% of the minimum days on hand for 2+ weeks");
    expect(screen.getByTitle("Week of 14 Dec: Stockout")).toBeInTheDocument();
  });

  it("filters the list by alert", async () => {
    stubApi();
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: /^Stockout.*Projected stock/ }));
    expect(screen.getAllByRole("button", { name: /Wegovy/ })).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: /Critically low/ }));
    expect(screen.getByText("Nothing in this group.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /All that need attention/ }));
    expect(screen.getAllByRole("button", { name: /Wegovy/ })).toHaveLength(2);
  });

  it("opens an item, goes to explore, and marks items with an open what-if", async () => {
    stubApi();
    const handlers = renderPage({ whatIfs: ["DE|7001026"] });

    const row = await screen.findByRole("button", { name: /Germany/ });
    expect(within(row).getByText("What-if open")).toBeInTheDocument();
    fireEvent.click(row);
    fireEvent.click(screen.getByRole("button", { name: "See everything in Explore" }));

    expect(handlers.onOpen).toHaveBeenCalledWith(expect.objectContaining(GERMANY));
    expect(handlers.onExplore).toHaveBeenCalledOnce();
  });

  it("shows three steps on a first visit until they are dismissed", async () => {
    stubApi();
    const handlers = renderPage({ coach: true });

    expect(await screen.findByText("New here? It takes three steps")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Got it" }));

    expect(handlers.onDismissCoach).toHaveBeenCalledOnce();
  });

  it("copes with an empty scope and a week that starts next week", async () => {
    stubApi({
      "projection/overview": () =>
        overview({
          weeks: [],
          total_items: 0,
          counts: [0, 0, 0, 0, 0],
          items: [],
        }),
    });
    renderPage();

    expect(
      await screen.findByRole("heading", { name: "0 of 0 items need attention" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Nothing in this group.")).toBeInTheDocument();
  });

  it("names a start one week ahead in the singular", async () => {
    const [first] = overview().items;
    stubApi({
      "projection/overview": () => overview({ items: first ? [{ ...first, first_week: 1 }] : [] }),
    });
    renderPage();

    expect(await screen.findByText("In 1 week")).toBeInTheDocument();
  });

  it("reports a failure without showing the raw response", async () => {
    stubApi({ "projection/overview": () => new Response("upstream exploded", { status: 502 }) });
    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The projection could not be loaded.");
    expect(alert).not.toHaveTextContent("upstream exploded");
  });
});
