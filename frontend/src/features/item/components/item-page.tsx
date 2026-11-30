import { useQuery } from "@tanstack/react-query";
import { type ReactElement, useState } from "react";

import type { ItemQuery, ItemView, ProjectionContext, ProjectionQuery } from "@/client/types.gen";
import { ExportButton } from "@/components/export-button";
import { ArrowLeft, ArrowRight } from "@/components/icons";
import { FiguresTable } from "@/features/item/components/figures-table";
import { OrdersTable } from "@/features/item/components/orders-table";
import { StatTiles } from "@/features/item/components/stat-tiles";
import { StockChart } from "@/features/item/components/stock-chart";
import { Verdict } from "@/features/item/components/verdict";
import { WhatIfPanel } from "@/features/item/components/what-if-panel";
import { listChanges } from "@/features/item/lib/changes";
import { at, wholeDays } from "@/lib/format";
import { itemOptions } from "@/lib/projection-api";
import { toScenario, type WhatIf } from "@/lib/what-if";

/** Where the item sits in the worklist, so the planner can step through it. */
export interface Pager {
  position: number;
  total: number;
  onStep: (step: 1 | -1) => void;
}

interface Props {
  query: ProjectionQuery;
  context: ProjectionContext;
  item: { country_id: string; material_id: string };
  /** Status groups that count as supply on live data. */
  liveStatuses: readonly string[];
  /** Unit of measure of the quantities shown. */
  uom: string;
  whatIf: WhatIf;
  onWhatIf: (whatIf: WhatIf) => void;
  onBack: () => void;
  pager: Pager | null;
}

type Tab = "orders" | "figures";

function Crumbs({
  item,
  onBack,
  pager,
}: { item: ItemView } & Pick<Props, "onBack" | "pager">): ReactElement {
  return (
    <div className="crumbs">
      <button type="button" className="link" onClick={onBack}>
        Needs attention
      </button>
      <span className="muted">/</span>
      <span>{item.header.country}</span>
      {pager !== null && (
        <div className="pager">
          {pager.position} of {pager.total}
          <button
            type="button"
            className="round"
            aria-label="Previous item"
            onClick={() => {
              pager.onStep(-1);
            }}
          >
            <ArrowLeft />
          </button>
          <button
            type="button"
            className="round"
            aria-label="Next item"
            onClick={() => {
              pager.onStep(1);
            }}
          >
            <ArrowRight />
          </button>
        </div>
      )}
    </div>
  );
}

function Heading({ item, uom }: { item: ItemView; uom: string }): ReactElement {
  const now = at(item.baseline.cells, 0);
  const range =
    now.min_doh === null
      ? "no inventory policy"
      : `policy range ${wholeDays(now.min_doh)} to ${wholeDays(now.max_doh)} days on hand`;
  return (
    <>
      <h1 className="h-page">
        {item.header.country} · {item.header.material_text}
      </h1>
      <p className="h-sub">
        Material {item.header.material_id} · quantities in {uom} · {range}
      </p>
    </>
  );
}

interface TabsProps {
  item: ItemView;
  tab: Tab;
  onTab: (tab: Tab) => void;
}

function Tabs({ item, tab, onTab }: TabsProps): ReactElement {
  return (
    <div className="tabs" role="tablist">
      <button
        type="button"
        role="tab"
        aria-selected={tab === "orders"}
        onClick={() => {
          onTab("orders");
        }}
      >
        Supply orders ({item.orders.length})
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={tab === "figures"}
        onClick={() => {
          onTab("figures");
        }}
      >
        All figures by week
      </button>
    </div>
  );
}

interface LoadedProps extends Omit<Props, "item"> {
  item: ItemView;
  body: ItemQuery;
}

function Loaded(props: LoadedProps): ReactElement {
  const { item, body, whatIf, onWhatIf } = props;
  const active = body.scenario != null;
  const [panel, setPanel] = useState(active);
  const [tab, setTab] = useState<Tab>("orders");
  const shown = item.what_if ?? item.baseline;
  const changes = listChanges(whatIf, item, props.liveStatuses);
  const openPanel = (): void => {
    setPanel(true);
  };
  return (
    <div className={panel ? "item-grid with-panel" : "item-grid"}>
      <div>
        <Verdict
          item={item}
          shown={shown}
          actions={
            <>
              {!panel && (
                <button type="button" className="btn primary" onClick={openPanel}>
                  {active ? "Continue what-if" : "Try a what-if"}
                </button>
              )}
              <ExportButton body={body} label="Export" />
            </>
          }
        />
        <StatTiles item={item} shown={shown} />
        <StockChart item={item} shown={shown} />
        <div className="card tabbed">
          <Tabs item={item} tab={tab} onTab={setTab} />
          {tab === "orders" ? (
            <OrdersTable item={item} />
          ) : (
            <FiguresTable
              item={item}
              shown={shown}
              whatIf={whatIf}
              changes={changes.length}
              onWhatIf={onWhatIf}
              onReview={openPanel}
            />
          )}
        </div>
      </div>
      {panel && (
        <WhatIfPanel
          item={item}
          context={props.context}
          liveStatuses={props.liveStatuses}
          whatIf={whatIf}
          changes={changes}
          onWhatIf={onWhatIf}
          onClose={() => {
            setPanel(false);
          }}
          footer={
            <ExportButton
              body={body}
              label="Export what-if"
              className="btn primary small"
              disabled={!active}
            />
          }
        />
      )}
    </div>
  );
}

/** One country and material: why it needs attention, and what a what-if would change. */
export function ItemPage(props: Props): ReactElement {
  const body = { ...props.query, ...props.item, scenario: toScenario(props.whatIf) };
  const result = useQuery(itemOptions(body));
  if (result.isPending) {
    return (
      <p className="state" role="status">
        Projecting this item…
      </p>
    );
  }
  if (result.isError) {
    return (
      <p className="state" role="alert">
        This item could not be loaded.
      </p>
    );
  }
  return (
    <>
      <Crumbs item={result.data} onBack={props.onBack} pager={props.pager} />
      <Heading item={result.data} uom={props.uom} />
      <Loaded {...props} item={result.data} body={body} />
    </>
  );
}
