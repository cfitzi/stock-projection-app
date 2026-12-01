import type { ReactElement } from "react";

import type { ItemRef, Overview, OverviewItem } from "@/client/types.gen";
import { ArrowRight } from "@/components/icons";
import { StatusTag } from "@/components/status-tag";
import { MonthsHeader, WeekStrip } from "@/features/attention/components/week-strip";
import { useAlerts } from "@/hooks/use-alerts";
import { at, dayLabel, days, wholeDays } from "@/lib/format";
import { itemKey } from "@/lib/item";

interface Props {
  overview: Overview;
  /** Alert to show; `null` shows every item that needs attention. */
  only: number | null;
  /** Items with an open what-if, by item key. */
  whatIfs: ReadonlySet<string>;
  onOpen: (item: ItemRef) => void;
}

function startsIn(weeks: number): string {
  if (weeks === 0) {
    return "This week";
  }
  return weeks === 1 ? "In 1 week" : `In ${String(weeks)} weeks`;
}

function Row(props: {
  item: OverviewItem;
  overview: Overview;
  open: boolean;
  onOpen: Props["onOpen"];
}): ReactElement {
  const { item, overview } = props;
  return (
    <button
      type="button"
      className="row"
      onClick={() => {
        props.onOpen(item);
      }}
    >
      <StatusTag status={item.worst} />
      <span className="name">
        <b>
          {item.country} · {item.material_text}
          {props.open && <span className="tagw">What-if open</span>}
        </b>
        <span className="caption">Material {item.material_id}</span>
      </span>
      <span className="when">
        <b>{startsIn(item.first_week)}</b>
        <span className="caption">Week of {dayLabel(at(overview.weeks, item.first_week))}</span>
      </span>
      <WeekStrip weeks={overview.weeks} strip={item.strip} />
      <span className="doh">
        <b>{days(item.doh_now)}</b>{" "}
        <span className="caption">
          range {wholeDays(item.min_doh)}–{wholeDays(item.max_doh)}
        </span>
      </span>
      <span className="go">
        <ArrowRight />
      </span>
    </button>
  );
}

function Legend(): ReactElement {
  const alerts = useAlerts();
  return (
    <div className="legend">
      <span>Each bar is one week:</span>
      {[...alerts.urgent, alerts.code("none")].map((status) => (
        <span className="k" key={status}>
          <span className="strip">
            <i className={`s${String(status)}`} />
          </span>
          {alerts.label(status)}
        </span>
      ))}
    </div>
  );
}

/** The worklist: one row per item that needs attention, most urgent first. */
export function AttentionList({ overview, only, whatIfs, onOpen }: Props): ReactElement {
  const items = overview.items.filter((item) => only === null || item.worst === only);
  return (
    <div className="card">
      <div className="list-head">
        <span>Status</span>
        <span>Country and material</span>
        <span>Starts</span>
        <MonthsHeader weeks={overview.weeks} />
        <span>Days on hand now</span>
        <span />
      </div>
      {items.length === 0 && <div className="state">Nothing in this group.</div>}
      {items.map((item) => (
        <Row
          key={itemKey(item)}
          item={item}
          overview={overview}
          open={whatIfs.has(itemKey(item))}
          onOpen={onOpen}
        />
      ))}
      <Legend />
    </div>
  );
}
