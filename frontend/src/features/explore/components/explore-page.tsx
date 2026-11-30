import { useQuery } from "@tanstack/react-query";
import { type ReactElement, type ReactNode, useState } from "react";

import type {
  ExploreCell,
  ExploreGroup,
  ExploreQuery,
  ExploreView,
  ItemRef,
  ProjectionContext,
  ProjectionQuery,
} from "@/client/types.gen";
import { ChipMenu } from "@/components/chip-menu";
import { ChevronDown } from "@/components/icons";
import { Segmented } from "@/components/segmented";
import { StatusIcon } from "@/components/status-icon";
import { compact, dayLabel, monthLabel, quantity, wholeDays } from "@/lib/format";
import { exploreOptions } from "@/lib/projection-api";
import { ALERTS, statusLabel, WITHIN_RANGE } from "@/lib/status";

interface Props {
  query: ProjectionQuery;
  context: ProjectionContext;
  onOpen: (item: ItemRef) => void;
  /** The export button, composed by the app shell. */
  actions: ReactNode;
}

type Measure = "closing" | "doh" | "supply" | "demand";
type Period = "month" | "week";
type Grouping = NonNullable<ExploreQuery["group_by"]>;

const MEASURES: readonly { value: Measure; label: string }[] = [
  { value: "closing", label: "Closing stock" },
  { value: "doh", label: "Days on hand" },
  { value: "supply", label: "Supply" },
  { value: "demand", label: "Demand" },
];
const PERIODS: readonly { value: Period; label: string }[] = [
  { value: "month", label: "Months" },
  { value: "week", label: "Weeks" },
];
// How the table can be grouped: the dimension the API groups by, and its name here.
const GROUPINGS: readonly { value: Grouping; label: string }[] = [
  { value: "country", label: "Country" },
  { value: "region", label: "Region" },
  { value: "sales_area", label: "Sales area" },
  { value: "brand", label: "Brand" },
  { value: "therapy", label: "Therapy" },
  { value: "product", label: "Product" },
  { value: "segment", label: "Segment" },
];
/** Stock and days on hand are states at the end of a period and carry the alert colour. */
const STATE_MEASURES: readonly Measure[] = ["closing", "doh"];

function figure(cell: ExploreCell, measure: Measure): string {
  if (measure === "doh") {
    return wholeDays(cell.doh);
  }
  return measure === "closing" ? compact(cell.closing) : quantity(cell[measure]);
}

function ItemCell({ cell, measure }: { cell: ExploreCell; measure: Measure }): ReactElement {
  const marked = STATE_MEASURES.includes(measure);
  const negative = measure === "closing" && cell.closing <= 0;
  return (
    <td
      className={`${marked ? `c${String(cell.status)}` : ""}${negative ? " neg" : ""}`}
      title={statusLabel(cell.status)}
    >
      {figure(cell, measure)}
    </td>
  );
}

function GroupCell({ cell, measure }: { cell: ExploreCell; measure: Measure }): ReactElement {
  const flagged = STATE_MEASURES.includes(measure) && cell.status !== WITHIN_RANGE;
  return (
    <td title={statusLabel(cell.status)}>
      {flagged && <StatusIcon status={cell.status} size={12} />} {figure(cell, measure)}
    </td>
  );
}

interface GroupProps {
  group: ExploreGroup;
  measure: Measure;
  byCountry: boolean;
  open: boolean;
  onToggle: () => void;
  onOpen: Props["onOpen"];
}

function GroupRows({
  group,
  measure,
  byCountry,
  open,
  onToggle,
  onOpen,
}: GroupProps): ReactElement {
  const count = group.items.length;
  return (
    <>
      <tr className="parent">
        <td className="sticky">
          <button
            type="button"
            className={open ? "twist open" : "twist"}
            aria-expanded={open}
            aria-label={`${open ? "Collapse" : "Expand"} ${group.name}`}
            onClick={onToggle}
          >
            <ChevronDown />
          </button>
          {group.name}{" "}
          <span className="caption">
            {count} {count === 1 ? "item" : "items"}
            {group.attention > 0 && ` · ${String(group.attention)} need attention`}
          </span>
        </td>
        {group.cells.map((cell, index) => (
          <GroupCell key={String(index)} cell={cell} measure={measure} />
        ))}
      </tr>
      {open &&
        group.items.map((item) => (
          <tr
            className="child"
            key={`${item.country_id}|${item.material_id}`}
            onClick={() => {
              onOpen(item);
            }}
          >
            <td className="sticky">
              <button type="button" className="link plain">
                {byCountry ? item.material_text : `${item.country} · ${item.material_text}`}
              </button>{" "}
              <span className="caption">{item.material_id}</span>
            </td>
            {item.cells.map((cell, index) => (
              <ItemCell key={String(index)} cell={cell} measure={measure} />
            ))}
          </tr>
        ))}
    </>
  );
}

function Legend(): ReactElement {
  return (
    <div className="legend">
      <span>Cell colour marks the worst week in the period:</span>
      {ALERTS.map((status) => (
        <span className="k center" key={status}>
          <i className={`swatch st-${String(status)}`} />
          {statusLabel(status)}
        </span>
      ))}
    </div>
  );
}

interface TableProps {
  view: ExploreView;
  measure: Measure;
  byCountry: boolean;
  onOpen: Props["onOpen"];
}

function Table({ view, measure, byCountry, onOpen }: TableProps): ReactElement {
  // Until the planner opens or closes a group, the first one is open.
  const [toggled, setToggled] = useState<ReadonlySet<string> | null>(null);
  const open = toggled ?? new Set(view.groups.slice(0, 1).map((group) => group.name));
  const label = MEASURES.find((option) => option.value === measure)?.label ?? "";
  const kind = STATE_MEASURES.includes(measure) ? "end of period" : "total in period";
  if (view.groups.length === 0) {
    return <div className="card state">No items match this scope.</div>;
  }
  return (
    <div className="card">
      <div className="scroll">
        <table className="ex">
          <thead>
            <tr>
              <th className="sticky">
                {label}, {kind}
              </th>
              {view.periods.map((period) => (
                <th key={period}>
                  {view.period === "week" ? dayLabel(period) : monthLabel(period)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.groups.map((group) => (
              <GroupRows
                key={group.name}
                group={group}
                measure={measure}
                byCountry={byCountry}
                open={open.has(group.name)}
                onOpen={onOpen}
                onToggle={() => {
                  const next = new Set(open);
                  if (!next.delete(group.name)) {
                    next.add(group.name);
                  }
                  setToggled(next);
                }}
              />
            ))}
          </tbody>
        </table>
      </div>
      <Legend />
    </div>
  );
}

/** Everything in scope as one table: one figure at a time, grouped as the planner chooses. */
export function ExplorePage({ query, onOpen, actions }: Props): ReactElement {
  const [measure, setMeasure] = useState<Measure>("closing");
  const [period, setPeriod] = useState<Period>("month");
  const [groupBy, setGroupBy] = useState<Grouping>("country");
  const [onlyAttention, setOnlyAttention] = useState(false);
  const view = useQuery(
    exploreOptions({ ...query, period, group_by: groupBy, only_attention: onlyAttention }),
  );
  const grouping = GROUPINGS.find((option) => option.value === groupBy)?.label ?? groupBy;
  return (
    <>
      <div className="att-head flush">
        <div>
          <h1 className="h-page">
            Explore all{view.data ? ` ${String(view.data.total_items)}` : ""} items
          </h1>
          <p className="h-sub">
            One figure at a time, grouped the way you choose. Click a material to open it.
          </p>
        </div>
        {actions}
      </div>
      <div className="toolbar">
        <span className="lead">Group by</span>
        <ChipMenu label="Group by" text={grouping} options={GROUPINGS} onSelect={setGroupBy} />
        <span className="spacer" />
        <label className="toggle">
          <input
            type="checkbox"
            checked={onlyAttention}
            onChange={(event) => {
              setOnlyAttention(event.target.checked);
            }}
          />
          Only items that need attention
        </label>
        <Segmented label="Figure" value={measure} options={MEASURES} onChange={setMeasure} />
        <Segmented label="Periods" value={period} options={PERIODS} onChange={setPeriod} />
      </div>
      {view.isPending && (
        <p className="state" role="status">
          Projecting stock…
        </p>
      )}
      {view.isError && (
        <p className="state" role="alert">
          The table could not be loaded.
        </p>
      )}
      {view.data && (
        <Table
          view={view.data}
          measure={measure}
          byCountry={groupBy === "country"}
          onOpen={onOpen}
        />
      )}
    </>
  );
}
