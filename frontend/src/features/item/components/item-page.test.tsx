import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { ItemQuery } from "@/client/types.gen";
import { ItemPage, type Pager } from "@/features/item/components/item-page";
import { standardView, toQuery } from "@/lib/view";
import { NO_WHAT_IF, type WhatIf } from "@/lib/what-if";
import { bodies, type Call, context, itemView, STANDARD_STATUSES, stubApi } from "@/testing/api";
import { renderWithApi } from "@/testing/render";

interface Options {
  whatIf?: WhatIf;
  pager?: Pager | null;
  onBack?: () => void;
}

/** The page with the what-if kept in state, as the app shell keeps it. */
function Harness({ whatIf = NO_WHAT_IF, pager = null, onBack = vi.fn() }: Options) {
  const [current, setCurrent] = useState(whatIf);
  return (
    <ItemPage
      query={toQuery(standardView(context()))}
      context={context()}
      item={{ country_id: "DE", material_id: "7001026" }}
      liveStatuses={STANDARD_STATUSES}
      uom="u1"
      whatIf={current}
      onWhatIf={setCurrent}
      onBack={onBack}
      pager={pager}
    />
  );
}

async function renderPage(options: Options = {}): Promise<Call[]> {
  const calls = stubApi();
  renderWithApi(<Harness {...options} />);
  await screen.findByRole("heading", { name: "Germany · Wegovy 1 mg FlexTouch" });
  return calls;
}

function lastScenario(calls: Call[]): ItemQuery["scenario"] {
  return bodies<ItemQuery>(calls, "projection/item").at(-1)?.scenario;
}

async function openFigures(): Promise<void> {
  fireEvent.click(screen.getByRole("tab", { name: "All figures by week" }));
  await screen.findByText("You can type in this table.");
}

describe("ItemPage on live data", () => {
  it("says what the projection amounts to and frames it with four figures", async () => {
    await renderPage();

    expect(
      screen.getByRole("heading", { name: "Projected to run out in the week of 14 Dec" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Material 7001026 · quantities in u1 · policy range 14 to 42 days/),
    ).toBeInTheDocument();
    expect(screen.getByText("Latest count, Sun 29 Nov")).toBeInTheDocument();
    expect(screen.getByText("70k")).toBeInTheDocument();
    expect(screen.getByText("14 d")).toBeInTheDocument();
    expect(screen.getByText("Week of 7 Dec")).toBeInTheDocument();
    expect(screen.getByText("−40k")).toHaveClass("neg");
    expect(
      screen.getByRole("img", { name: /Projected closing stock by week/ }),
    ).toBeInTheDocument();
    expect(screen.queryByText("What-if")).not.toBeInTheDocument();
  });

  it("lists the orders and why one does not count", async () => {
    await renderPage();

    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveTextContent("9 Dec4500100In transit (50)30kCounted");
    expect(rows[2]).toHaveTextContent("Not counted: status not selected");
  });

  it("shows a week's figures when the chart is hovered", async () => {
    await renderPage();
    const chart = screen.getByRole("img", { name: /Projected closing stock by week/ });
    const plot = chart.parentElement!;
    vi.spyOn(plot, "getBoundingClientRect").mockReturnValue({ left: 0, width: 1000 } as DOMRect);

    fireEvent.mouseMove(plot, { clientX: 600 });
    const tip = screen.getByRole("status");
    expect(tip).toHaveTextContent("Week of 14 Dec · W51");
    expect(tip).toHaveTextContent("Not counted60k");
    expect(within(tip).getByText("−16k")).toHaveClass("neg");

    fireEvent.mouseMove(plot, { clientX: 5 });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    fireEvent.mouseMove(plot, { clientX: 600 });
    fireEvent.mouseLeave(plot);
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("goes back, and steps through the worklist", async () => {
    const onBack = vi.fn();
    const onStep = vi.fn();
    await renderPage({ onBack, pager: { position: 1, total: 9, onStep } });

    fireEvent.click(screen.getByRole("button", { name: "Needs attention" }));
    fireEvent.click(screen.getByRole("button", { name: "Next item" }));
    fireEvent.click(screen.getByRole("button", { name: "Previous item" }));

    expect(screen.getByText(/1 of 9/)).toBeInTheDocument();
    expect(onBack).toHaveBeenCalledOnce();
    expect(onStep.mock.calls).toEqual([[1], [-1]]);
  });

  it("reports a failure", async () => {
    stubApi({ "projection/item": () => new Response("boom", { status: 404 }) });
    renderWithApi(<Harness />);

    expect(await screen.findByRole("alert")).toHaveTextContent("This item could not be loaded.");
  });

  it("copes with an item that has no policy, no stock count and no supply", async () => {
    stubApi({
      "projection/item": (body: ItemQuery) => {
        const view = itemView(body);
        const bare = view.baseline.cells.map((cell) => ({
          ...cell,
          doh: null,
          min_doh: null,
          max_doh: null,
          pol_min: null,
          pol_max: null,
        }));
        return {
          ...view,
          header: { ...view.header, stock_date: null },
          orders: [],
          baseline: {
            cells: bare,
            summary: { ...view.baseline.summary, next_supply_week: null, min_closing: 500 },
          },
        };
      },
    });
    renderWithApi(<Harness />);

    expect(await screen.findByText(/no inventory policy/)).toBeInTheDocument();
    expect(screen.getByText("No stock count found")).toBeInTheDocument();
    expect(screen.getByText("None in this horizon")).toBeInTheDocument();
    expect(screen.getByText("No orders for this item.")).toBeInTheDocument();
    expect(screen.getByText("500")).not.toHaveClass("neg");
  });
});

describe("ItemPage what-if panel", () => {
  it("opens on request and starts with nothing changed", async () => {
    await renderPage();

    fireEvent.click(screen.getByRole("button", { name: "Try a what-if" }));
    const panel = screen.getByRole("complementary", { name: "What-if" });

    expect(within(panel).getByText("None yet. You are looking at live data.")).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Reset all" })).toBeDisabled();
    expect(within(panel).getByRole("button", { name: "Export what-if" })).toBeDisabled();
    expect(within(panel).getByText("1 order · off by default")).toBeInTheDocument();

    fireEvent.click(within(panel).getByRole("button", { name: "Close what-if" }));
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
  });

  it("sends each change to the API and shows its effect next to live data", async () => {
    const calls = await renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Try a what-if" }));

    fireEvent.change(screen.getByRole("slider", { name: "Demand change in percent" }), {
      target: { value: "-10" },
    });

    expect(await screen.findByText("Demand −10%")).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: /Within the policy range for the whole horizon/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/On live data: projected to run out in the week of 14 Dec\./),
    ).toBeInTheDocument();
    expect(lastScenario(calls)).toMatchObject({ demand_pct: -10 });
    expect(screen.getByText("Weeks out of stock").parentElement).toHaveTextContent(
      "Weeks out of stock2→0 (better)",
    );
    expect(screen.getByText("Lowest days on hand").parentElement).toHaveTextContent("(better)");
    expect(screen.getByText("Live data")).toBeInTheDocument();
  });

  it("counts status groups and single orders, and moves an order", async () => {
    const calls = await renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Try a what-if" }));

    fireEvent.click(screen.getByRole("checkbox", { name: /Unconfirmed Orders \(10\)/ }));
    expect(await screen.findByText("Counting Unconfirmed Orders (10) orders")).toBeInTheDocument();
    expect(lastScenario(calls)?.statuses).toContain("Unconfirmed Orders (10)");

    fireEvent.click(screen.getByRole("checkbox", { name: "Count order 4500100" }));
    expect(await screen.findByText("Order 4500100 left out")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Order 4500100 one week earlier" }));
    expect(await screen.findByText("Order 4500100 moved from 9 Dec to 2 Dec")).toBeInTheDocument();
    expect(lastScenario(calls)?.orders).toEqual([
      { key: "o1", include: false, arrival_date: "2026-12-02" },
    ]);

    // Moving it back is no change: the answer for that what-if is already known.
    fireEvent.click(screen.getByRole("button", { name: "Order 4500100 one week later" }));
    expect(screen.queryByText(/Order 4500100 moved/)).not.toBeInTheDocument();
    expect(screen.getByText("Order 4500100 left out")).toBeInTheDocument();
  });

  it("adds supply, undoes a single change and resets everything", async () => {
    const calls = await renderPage();
    fireEvent.click(screen.getByRole("button", { name: "Try a what-if" }));
    const add = screen.getByRole("button", { name: "Add" });

    fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity to add" }), {
      target: { value: "0" },
    });
    expect(add).toBeDisabled();
    fireEvent.change(screen.getByRole("spinbutton", { name: "Quantity to add" }), {
      target: { value: "40000" },
    });
    fireEvent.change(screen.getByRole("combobox", { name: "Week to add supply in" }), {
      target: { value: "2026-12-14" },
    });
    fireEvent.click(add);

    expect(await screen.findByText("Added 40k in the week of 14 Dec")).toBeInTheDocument();
    expect(lastScenario(calls)?.supply).toEqual([{ week: "2026-12-14", qty: 40000 }]);
    expect(screen.getByText("Your changes (1)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Undo: Added 40k/ }));
    expect(await screen.findByText("None yet. You are looking at live data.")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("slider"), { target: { value: "20" } });
    fireEvent.click(await screen.findByRole("button", { name: "Reset all" }));
    expect(await screen.findByText("None yet. You are looking at live data.")).toBeInTheDocument();
  });

  it("opens straight away for an item that already has a what-if", async () => {
    await renderPage({ whatIf: { ...NO_WHAT_IF, demandPct: 60 } });

    expect(screen.getByRole("complementary", { name: "What-if" })).toBeInTheDocument();
    expect(screen.getByText("+60%")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Continue what-if" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Close what-if" }));
    expect(screen.getByRole("button", { name: "Continue what-if" })).toBeInTheDocument();
  });
});

describe("ItemPage figures table", () => {
  it("takes a typed demand figure and can carry it to all later weeks", async () => {
    const calls = await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: "Demand used, week of 7 Dec" }));
    const input = screen.getByRole("textbox", { name: "Demand used, week of 7 Dec" });
    expect(input).toHaveValue("24k");
    fireEvent.change(input, { target: { value: "30k" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(await screen.findByText("1 change in your what-if.")).toBeInTheDocument();
    expect(lastScenario(calls)?.demand).toEqual([{ week: "2026-12-07", qty: 30000 }]);
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    fireEvent.click(await screen.findByRole("button", { name: "Use 30k in all later weeks" }));
    await waitFor(() => {
      expect(lastScenario(calls)?.demand).toHaveLength(3);
    });
    expect(screen.queryByRole("button", { name: /in all later weeks/ })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Review changes" }));
    expect(screen.getByText("Demand set to 30k from 7 Dec to 21 Dec")).toBeInTheDocument();
  });

  it("keeps a cell open on text that is no quantity, and Escape gives up", async () => {
    const calls = await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: "Demand used, week of 30 Nov" }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "soon" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(input).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(input, { target: { value: "5" } });
    expect(input).toHaveAttribute("aria-invalid", "false");
    fireEvent.keyDown(input, { key: "Escape" });

    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(lastScenario(calls)).toBeNull();
  });

  it("moves on with Tab, back with Shift+Tab, and stops at the ends", async () => {
    await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: "Demand used, week of 14 Dec" }));
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Tab" });
    expect(
      screen.getByRole("textbox", { name: "Demand used, week of 21 Dec" }),
    ).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Tab" });
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Demand used, week of 7 Dec" }));
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Tab", shiftKey: true });
    expect(
      screen.getByRole("textbox", { name: "Demand used, week of 30 Nov" }),
    ).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "a" });
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Tab", shiftKey: true });
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("keeps what was typed when the planner clicks away", async () => {
    const calls = await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: "Supply counted, week of 7 Dec" }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "45k" } });
    fireEvent.blur(input);

    expect(await screen.findByText("1 change in your what-if.")).toBeInTheDocument();
    expect(lastScenario(calls)?.supply).toEqual([{ week: "2026-12-07", qty: 15000 }]);
    expect(screen.queryByRole("button", { name: /in all later weeks/ })).not.toBeInTheDocument();
  });

  it("drops text that is no quantity when the planner clicks or tabs away", async () => {
    const calls = await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: "Supply counted, week of 30 Nov" }));
    expect(screen.getByRole("textbox")).toHaveValue("");
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "lots" } });
    fireEvent.blur(screen.getByRole("textbox"));
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Supply counted, week of 30 Nov" }));
    fireEvent.blur(screen.getByRole("textbox"));
    expect(lastScenario(calls)).toBeNull();
  });

  it("counts supply that is left out with one click", async () => {
    const calls = await renderPage();
    await openFigures();

    fireEvent.click(screen.getByRole("button", { name: /Count it/ }));

    expect(await screen.findByText("1 change in your what-if.")).toBeInTheDocument();
    expect(lastScenario(calls)?.orders).toEqual([{ key: "o2", include: true, arrival_date: null }]);
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Supply counted, week of 14 Dec" }),
      ).toHaveTextContent("60k0");
    });
    fireEvent.click(screen.getByRole("tab", { name: "Supply orders (2)" }));
    expect(screen.getByText("Counted in your what-if")).toBeInTheDocument();
  });

  it("shows purchase requisitions and the policy in days as plain rows", async () => {
    await renderPage();
    await openFigures();

    expect(screen.getByRole("row", { name: /Purchase requisitions/ })).toHaveTextContent("500");
    expect(screen.getByRole("row", { name: /Minimum days/ })).toHaveTextContent("14141414");
    expect(screen.getByRole("row", { name: /Closing stock, projected/ })).toHaveTextContent("−16k");
  });
});
