import { fireEvent, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import type { SearchQuery } from "@/client/types.gen";
import { Freshness } from "@/features/shell/components/freshness";
import { ScopeBar } from "@/features/shell/components/scope-bar";
import { Search } from "@/features/shell/components/search";
import { TopBar } from "@/features/shell/components/top-bar";
import { standardView, toQuery, type ViewState } from "@/lib/view";
import { bodies, context, GERMANY, stubApi } from "@/testing/api";
import { renderWithApi } from "@/testing/render";

/** The scope bar with the view kept in state, as the app shell keeps it. */
function Scope({ seen }: { seen: (view: ViewState) => void }) {
  const [view, setView] = useState(() => standardView(context()));
  return (
    <ScopeBar
      view={view}
      context={context()}
      onChange={(next) => {
        seen(next);
        setView(next);
      }}
    />
  );
}

function renderScope(): { last: () => ViewState | undefined } {
  const seen = vi.fn<(view: ViewState) => void>();
  renderWithApi(<Scope seen={seen} />);
  return { last: () => seen.mock.lastCall?.[0] };
}

function pick(menu: string, option: string): void {
  fireEvent.click(screen.getByRole("button", { name: menu }));
  fireEvent.click(screen.getByRole("button", { name: option }));
}

describe("ScopeBar", () => {
  it("reads as a sentence and changes brand, region and horizon", () => {
    const scope = renderScope();

    pick("Brand: Wegovy", "Ozempic");
    expect(scope.last()?.filters).toMatchObject({ brand: ["Ozempic"] });

    pick("Region: Region EUCAN", "All regions");
    expect(screen.getByRole("button", { name: "Region: All regions" })).toBeInTheDocument();

    pick("Horizon: 26 weeks", "52 weeks");
    expect(scope.last()?.weeks).toBe(52);
  });

  it("offers the standard view and everything the planner can see", () => {
    const scope = renderScope();

    pick("Saved views: Saved views", "Everything I can see");
    expect(scope.last()?.filters).toEqual({});
    expect(screen.getByRole("button", { name: "Brand: All brands" })).toBeInTheDocument();

    pick("Saved views: Saved views", "Standard view");
    expect(scope.last()?.filters).toEqual({ region: ["Region EUCAN"], brand: ["Wegovy"] });
  });

  it("closes a menu on Escape or a click elsewhere", () => {
    renderScope();

    fireEvent.click(screen.getByRole("button", { name: "Brand: Wegovy" }));
    expect(screen.getByRole("listbox", { name: "Brand" })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Enter" });
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Brand: Wegovy" }));
    fireEvent.mouseDown(screen.getByRole("listbox", { name: "Brand" }));
    expect(screen.getByRole("listbox", { name: "Brand" })).toBeInTheDocument();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});

describe("Assumptions", () => {
  it("keeps every setting of the calculation in one place, closed until asked for", () => {
    const scope = renderScope();

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Assumptions: standard/ }));
    expect(screen.getByText("All standard.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back to standard" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Forecast" }));
    fireEvent.click(screen.getByRole("button", { name: "Left out" }));
    fireEvent.click(screen.getByRole("button", { name: "u3" }));
    pick("Forecast version: 202611 (local) + Base", "202610 (local) + Base");

    expect(scope.last()).toMatchObject({
      demand_basis: "forecast",
      include_purchase_reqs: false,
      uom: "u3",
      version: { version: "OMP-202610-local" },
    });
    expect(screen.getByText("4 changed from standard.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Assumptions: 4 changed/ })).toBeInTheDocument();
  });

  it("chooses which order statuses count, and goes back to standard", () => {
    const scope = renderScope();
    fireEvent.click(screen.getByRole("button", { name: /Assumptions: standard/ }));

    fireEvent.click(screen.getByRole("button", { name: /2 of 3 statuses/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Unconfirmed Orders \(10\)/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Completed \(50\)/ }));
    expect(scope.last()?.statuses).toEqual(["In transit (50)", "Unconfirmed Orders (10)"]);

    fireEvent.click(screen.getByRole("button", { name: "Counted" }));
    fireEvent.click(screen.getByRole("button", { name: "Back to standard" }));
    expect(scope.last()?.statuses).toEqual(["In transit (50)", "Completed (50)"]);
    expect(screen.getByText("All standard.")).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Search", () => {
  it("finds an item once two letters are typed, and opens it", async () => {
    const calls = stubApi();
    const onOpen = vi.fn();
    renderWithApi(<Search query={toQuery(standardView(context()))} onOpen={onOpen} />);
    const input = screen.getByRole("searchbox", { name: "Find a country or material" });

    fireEvent.change(input, { target: { value: "g" } });
    expect(calls).toHaveLength(0);
    fireEvent.change(input, { target: { value: "ger" } });
    fireEvent.click(await screen.findByRole("button", { name: /Germany · Wegovy 1 mg/ }));

    expect(onOpen).toHaveBeenCalledWith(GERMANY);
    expect(input).toHaveValue("");
    expect(bodies<SearchQuery>(calls, "projection/search")[0]?.text).toBe("ger");
  });

  it("says when nothing is found, and closes on a click elsewhere", async () => {
    stubApi({ "projection/search": () => [] });
    renderWithApi(<Search query={toQuery(standardView(context()))} onOpen={vi.fn()} />);

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzz" } });
    expect(await screen.findByText("Nothing found.")).toBeInTheDocument();

    fireEvent.mouseDown(document.body);
    expect(screen.getByRole("searchbox")).toHaveValue("");
  });
});

describe("Freshness", () => {
  it("says when data was read and how fresh each table is", () => {
    stubApi();
    renderWithApi(
      <Freshness
        context={context()}
        readAt="2026-11-30T08:40:00"
        footer={<span>API is up</span>}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Data read 08:40" }));

    const dialog = screen.getByRole("dialog", { name: "Data freshness" });
    expect(dialog).toHaveTextContent("Read from the gold layer at 08:40.");
    expect(dialog).toHaveTextContent("The app re-reads every 30 minutes.");
    expect(dialog).toHaveTextContent("Order book");
    expect(dialog).toHaveTextContent("10 countries, read as user");
    expect(dialog).toHaveTextContent("API is up");
  });

  it("re-reads the data on request", async () => {
    const calls = stubApi();
    renderWithApi(<Freshness context={context()} readAt={null} footer={null} />);

    fireEvent.click(screen.getByRole("button", { name: "Reading data" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Not read yet.");
    fireEvent.click(screen.getByRole("button", { name: "Reload now" }));

    await waitFor(() => {
      expect(bodies(calls, "projection/reload")).toHaveLength(1);
    });
    fireEvent.click(screen.getByRole("button", { name: "Reading data" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("says so when the app shows demo data", () => {
    renderWithApi(
      <Freshness context={context({ data_source: "demo" })} readAt={null} footer={null} />,
    );

    expect(screen.getByRole("button", { name: "Demo data" })).toBeInTheDocument();
  });
});

describe("TopBar", () => {
  it("names the two screens, counts what needs attention and shows who is signed in", () => {
    const onNavigate = vi.fn();
    renderWithApi(
      <TopBar
        screen="attention"
        attention={9}
        email="pia.larsen@example.com"
        onNavigate={onNavigate}
      >
        <span>slot</span>
      </TopBar>,
    );

    expect(screen.getByRole("button", { name: "Needs attention 9" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByTitle("Signed in as pia.larsen@example.com")).toHaveTextContent("PL");
    fireEvent.click(screen.getByRole("button", { name: "Explore all" }));
    fireEvent.click(screen.getByRole("button", { name: "Needs attention 9" }));

    expect(onNavigate.mock.calls).toEqual([["explore"], ["attention"]]);
  });

  it("shows no count until it is known", () => {
    renderWithApi(
      <TopBar screen="explore" attention={null} email="local-developer" onNavigate={vi.fn()}>
        {null}
      </TopBar>,
    );

    expect(screen.getByRole("button", { name: "Needs attention" })).not.toHaveAttribute(
      "aria-current",
    );
    expect(screen.getByRole("button", { name: "Explore all" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });
});
