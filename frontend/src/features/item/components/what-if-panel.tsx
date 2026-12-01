import { type ReactElement, type ReactNode, useState } from "react";

import type { ItemView, OrderView, ProjectionContext, Summary } from "@/client/types.gen";
import { ArrowLeft, ArrowRight, Close } from "@/components/icons";
import { StatusTag } from "@/components/status-tag";
import { useDebouncedCallback } from "@/hooks/use-debounce";
import type { Change } from "@/features/item/lib/changes";
import {
  addSupply,
  arrivalOf,
  moveOrder,
  setDemandPct,
  setOrderCounted,
  toggleStatus,
} from "@/features/item/lib/edit";
import { at, compact, dayLabel, days, wholeDays } from "@/lib/format";
import { NO_WHAT_IF, type WhatIf } from "@/lib/what-if";

interface Props {
  item: ItemView;
  context: ProjectionContext;
  /** Status groups that count as supply on live data. */
  liveStatuses: readonly string[];
  whatIf: WhatIf;
  changes: Change[];
  onWhatIf: (whatIf: WhatIf) => void;
  onClose: () => void;
  /** The export button, composed by the page. */
  footer: ReactNode;
}

// How far the slider reaches. Larger changes can be typed in the table.
const SLIDER_REACH = 50;
const SLIDER_STEP = 5;
// While the slider moves, the projection is asked for once it rests.
const SLIDER_REST_MS = 250;
const ORDERS_SHOWN = 6;
const ADD_ROUND_TO = 1000;
const ADD_WEEKS_OF_DEMAND = 2;

function Section(props: { title: string; hint?: string; children: ReactNode }): ReactElement {
  return (
    <div className="psec">
      <h4>{props.title}</h4>
      {props.hint !== undefined && <div className="hint">{props.hint}</div>}
      {props.children}
    </div>
  );
}

interface EffectRow {
  name: string;
  before: string;
  after: string;
  /** Whether a lower figure is the better one; `null` when neither is. */
  lowerIsBetter: boolean | null;
  delta: number;
}

function verdictOf(row: EffectRow): "" | "better" | "worse" {
  if (row.lowerIsBetter === null || row.delta === 0) {
    return "";
  }
  return row.delta < 0 === row.lowerIsBetter ? "better" : "worse";
}

function effectRows(live: Summary, now: Summary): EffectRow[] {
  const whole = (value: number | null): number => Math.round(value ?? 0);
  return [
    {
      name: "Weeks out of stock",
      before: String(live.stockout_weeks),
      after: String(now.stockout_weeks),
      lowerIsBetter: true,
      delta: now.stockout_weeks - live.stockout_weeks,
    },
    {
      name: "Lowest days on hand",
      before: days(live.min_doh),
      after: days(now.min_doh),
      lowerIsBetter: false,
      delta: whole(now.min_doh) - whole(live.min_doh),
    },
    {
      name: "Highest days on hand",
      before: days(live.max_doh),
      after: days(now.max_doh),
      lowerIsBetter: null,
      delta: 0,
    },
  ];
}

function Effect({ item }: { item: ItemView }): ReactElement {
  if (item.what_if === null) {
    return (
      <div className="hint">
        Change something below and the chart updates. Your version is drawn next to the live
        projection.
      </div>
    );
  }
  return (
    <div className="impact">
      {effectRows(item.baseline.summary, item.what_if.summary).map((row) => {
        const verdict = verdictOf(row);
        return (
          <div className="impact-row" key={row.name}>
            <span className="t">{row.name}</span>
            <span className="a">{row.before}</span>
            <span className="arrow">→</span>
            <span className={`b ${verdict}`}>
              {row.after}
              {verdict !== "" && <span className="sr"> ({verdict})</span>}
            </span>
          </div>
        );
      })}
      <div className="impact-row result">
        <span className="t">Result</span>
        <span className="b">
          <StatusTag status={item.what_if.summary.worst} />
        </span>
      </div>
    </div>
  );
}

function signed(percent: number): string {
  return `${percent > 0 ? "+" : ""}${String(percent)}%`;
}

function DemandSlider({ whatIf, onWhatIf }: Pick<Props, "whatIf" | "onWhatIf">): ReactElement {
  // The value under the planner's hand, until the what-if takes it.
  const [moving, setMoving] = useState<number | null>(null);
  const settle = useDebouncedCallback((demandPct: number) => {
    setMoving(null);
    onWhatIf(setDemandPct(whatIf, demandPct));
  }, SLIDER_REST_MS);
  const shown = moving ?? whatIf.demandPct;
  return (
    <div className="slider">
      <input
        type="range"
        aria-label="Demand change in percent"
        min={-SLIDER_REACH}
        max={SLIDER_REACH}
        step={SLIDER_STEP}
        value={Math.max(-SLIDER_REACH, Math.min(SLIDER_REACH, shown))}
        onChange={(event) => {
          const demandPct = Number(event.target.value);
          setMoving(demandPct);
          settle(demandPct);
        }}
      />
      <output>{signed(shown)}</output>
    </div>
  );
}

function StatusChecks(
  props: Pick<Props, "item" | "context" | "liveStatuses" | "whatIf" | "onWhatIf">,
): ReactElement {
  const counted = props.whatIf.statuses ?? props.liveStatuses;
  return (
    <>
      {props.context.status_groups.map((group) => {
        const orders = props.item.orders.filter((o) => o.status_group === group.name).length;
        return (
          <label className="check" key={group.name}>
            <input
              type="checkbox"
              checked={counted.includes(group.name)}
              onChange={() => {
                props.onWhatIf(toggleStatus(props.whatIf, group.name, props.liveStatuses));
              }}
            />
            {group.name}
            <small>
              {orders === 0 ? "none" : `${String(orders)} ${orders === 1 ? "order" : "orders"}`}
              {group.counted_by_default ? "" : " · off by default"}
            </small>
          </label>
        );
      })}
    </>
  );
}

function OrderRow(props: { order: OrderView } & Pick<Props, "whatIf" | "onWhatIf">): ReactElement {
  const { order, whatIf, onWhatIf } = props;
  return (
    <div className="ord">
      <input
        type="checkbox"
        aria-label={`Count order ${order.order_id}`}
        checked={order.what_if_counted}
        onChange={(event) => {
          onWhatIf(setOrderCounted(whatIf, order, event.target.checked));
        }}
      />
      <b>
        {compact(order.qty)} · {order.status_group}
      </b>
      <span className="stepper">
        <button
          type="button"
          aria-label={`Order ${order.order_id} one week earlier`}
          onClick={() => {
            onWhatIf(moveOrder(whatIf, order, -1));
          }}
        >
          <ArrowLeft />
        </button>
        <span>{dayLabel(arrivalOf(whatIf, order))}</span>
        <button
          type="button"
          aria-label={`Order ${order.order_id} one week later`}
          onClick={() => {
            onWhatIf(moveOrder(whatIf, order, 1));
          }}
        >
          <ArrowRight />
        </button>
      </span>
      <small>Order {order.order_id}</small>
    </div>
  );
}

function Orders({
  item,
  whatIf,
  onWhatIf,
}: Pick<Props, "item" | "whatIf" | "onWhatIf">): ReactElement {
  const [all, setAll] = useState(false);
  const later = item.orders.length - ORDERS_SHOWN;
  return (
    <>
      {item.orders.slice(0, all ? undefined : ORDERS_SHOWN).map((order) => (
        <OrderRow key={order.key} order={order} whatIf={whatIf} onWhatIf={onWhatIf} />
      ))}
      {later > 0 && !all && (
        <button
          type="button"
          className="link more"
          onClick={() => {
            setAll(true);
          }}
        >
          Show {later} later orders
        </button>
      )}
    </>
  );
}

function AddSupply({
  item,
  whatIf,
  onWhatIf,
}: Pick<Props, "item" | "whatIf" | "onWhatIf">): ReactElement {
  const suggested = Math.max(0, item.baseline.summary.first_week - 1);
  const typical = at(item.baseline.cells, 0).demand * ADD_WEEKS_OF_DEMAND;
  const [week, setWeek] = useState(at(item.weeks, suggested));
  const [qty, setQty] = useState(String(Math.round(typical / ADD_ROUND_TO) * ADD_ROUND_TO));
  return (
    <div className="addrow">
      <select
        aria-label="Week to add supply in"
        value={week}
        onChange={(event) => {
          setWeek(event.target.value);
        }}
      >
        {item.weeks.map((option) => (
          <option key={option} value={option}>
            Week of {dayLabel(option)}
          </option>
        ))}
      </select>
      <input
        type="number"
        aria-label="Quantity to add"
        step={ADD_ROUND_TO}
        value={qty}
        onChange={(event) => {
          setQty(event.target.value);
        }}
      />
      <button
        type="button"
        className="btn ghost small"
        disabled={!(Number(qty) > 0)}
        onClick={() => {
          onWhatIf(addSupply(whatIf, week, Number(qty)));
        }}
      >
        Add
      </button>
    </div>
  );
}

function Changes({
  changes,
  whatIf,
  onWhatIf,
}: Pick<Props, "changes" | "whatIf" | "onWhatIf">): ReactElement {
  if (changes.length === 0) {
    return <div className="hint">None yet. You are looking at live data.</div>;
  }
  return (
    <>
      {changes.map((change) => (
        <div className="change" key={change.id}>
          <span>{change.text}</span>
          <button
            type="button"
            className="link"
            aria-label={`Undo: ${change.text}`}
            onClick={() => {
              onWhatIf(change.undo(whatIf));
            }}
          >
            Undo
          </button>
        </div>
      ))}
    </>
  );
}

/** Every lever of a what-if in one place, with its effect and the way back. */
export function WhatIfPanel(props: Props): ReactElement {
  const { item, whatIf, changes, onWhatIf } = props;
  const lowest = wholeDays(item.baseline.summary.min_doh);
  return (
    <aside className="card panel" aria-label="What-if">
      <div className="panel-head">
        <div>
          <h3>What-if</h3>
          <p>Only you see this. Live data is not changed.</p>
        </div>
        <button type="button" aria-label="Close what-if" onClick={props.onClose}>
          <Close />
        </button>
      </div>
      <Section title="Effect">
        <Effect item={item} />
      </Section>
      <Section title="Demand" hint="Raise or lower demand in every week">
        <DemandSlider whatIf={whatIf} onWhatIf={onWhatIf} />
      </Section>
      <Section
        title="Which orders count as supply"
        hint="By order status, from earliest to latest stage"
      >
        <StatusChecks {...props} />
      </Section>
      <Section title="Single orders" hint="Untick to leave one out, or move its arrival week">
        <Orders item={item} whatIf={whatIf} onWhatIf={onWhatIf} />
      </Section>
      <Section
        title="Add supply"
        hint={`Extra quantity that is not an order yet. Lowest point on live data: ${lowest} days on hand`}
      >
        <AddSupply item={item} whatIf={whatIf} onWhatIf={onWhatIf} />
      </Section>
      <Section
        title={changes.length === 0 ? "Your changes" : `Your changes (${String(changes.length)})`}
      >
        <Changes changes={changes} whatIf={whatIf} onWhatIf={onWhatIf} />
      </Section>
      <div className="panel-foot">
        {props.footer}
        <button
          type="button"
          className="btn ghost small"
          disabled={changes.length === 0}
          onClick={() => {
            onWhatIf(NO_WHAT_IF);
          }}
        >
          Reset all
        </button>
      </div>
    </aside>
  );
}
