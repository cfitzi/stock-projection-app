import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { ExploreQuery } from "@/client/types.gen";
import { ExplorePage } from "@/features/explore/components/explore-page";
import { standardView, toQuery } from "@/lib/view";
import { bodies, context, exploreView, GERMANY, stubApi } from "@/testing/api";
import { renderWithApi } from "@/testing/render";

function renderPage() {
  const onOpen = vi.fn();
  renderWithApi(
    <ExplorePage
      query={toQuery(standardView(context()))}
      context={context()}
      onOpen={onOpen}
      actions={<button type="button">Export to Excel</button>}
    />,
  );
  return onOpen;
}

describe("ExplorePage", () => {
  it("shows every item in scope by month, the first group open", async () => {
    const calls = stubApi();
    renderPage();

    expect(screen.getByRole("status")).toHaveTextContent("Projecting stock…");
    expect(await screen.findByRole("heading", { name: "Explore all 2 items" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Jan 2027" })).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "Closing stock, end of period" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Wegovy 2.4 mg FlexTouch" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wegovy 1 mg FlexTouch" })).not.toBeInTheDocument();
    expect(screen.getAllByText(/1 item · 1 need attention/)).toHaveLength(2);
    expect(bodies<ExploreQuery>(calls, "projection/explore")[0]).toMatchObject({
      period: "month",
      group_by: "country",
      only_attention: false,
    });
  });

  it("opens and closes groups, and opens an item", async () => {
    stubApi();
    const onOpen = renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Expand Germany" }));
    fireEvent.click(screen.getByRole("button", { name: "Wegovy 1 mg FlexTouch" }));
    fireEvent.click(screen.getByRole("button", { name: "Collapse Germany" }));

    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining(GERMANY));
    expect(screen.queryByRole("button", { name: "Wegovy 1 mg FlexTouch" })).not.toBeInTheDocument();
  });

  it("switches the figure without asking the API again", async () => {
    const calls = stubApi();
    renderPage();
    await screen.findByRole("heading", { name: "Explore all 2 items" });

    fireEvent.click(screen.getByRole("button", { name: "Days on hand" }));
    expect(
      screen.getByRole("columnheader", { name: "Days on hand, end of period" }),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("cell", { name: /^14$|14/ }).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "Supply" }));
    expect(
      screen.getByRole("columnheader", { name: "Supply, total in period" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Demand" }));
    expect(screen.getAllByText("24k").length).toBeGreaterThan(0);
    expect(bodies(calls, "projection/explore")).toHaveLength(1);
  });

  it("asks again for weeks, another grouping, or only what needs attention", async () => {
    const calls = stubApi();
    renderPage();
    await screen.findByRole("heading", { name: "Explore all 2 items" });

    fireEvent.click(screen.getByRole("button", { name: "Weeks" }));
    expect(await screen.findByRole("columnheader", { name: "7 Dec" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("checkbox", { name: "Only items that need attention" }));
    expect(await screen.findByRole("heading", { name: "Explore all 1 items" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Group by: Country" }));
    fireEvent.click(screen.getByRole("button", { name: "Brand" }));
    expect(await screen.findByRole("button", { name: "Group by: Brand" })).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "Germany · Wegovy 1 mg FlexTouch" }),
    ).toBeInTheDocument();
    expect(bodies<ExploreQuery>(calls, "projection/explore").at(-1)).toMatchObject({
      period: "week",
      group_by: "brand",
      only_attention: true,
    });
  });

  it("says so when nothing matches the scope", async () => {
    stubApi({
      "projection/explore": (body: ExploreQuery) => ({
        ...exploreView(body),
        groups: [],
        total_items: 0,
      }),
    });
    renderPage();

    expect(await screen.findByText("No items match this scope.")).toBeInTheDocument();
  });

  it("reports a failure", async () => {
    stubApi({ "projection/explore": () => new Response("boom", { status: 502 }) });
    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("The table could not be loaded.");
  });
});
