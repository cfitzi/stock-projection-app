import type { ReactElement } from "react";

import type { ItemView, Projection } from "@/client/types.gen";
import { InfoTip } from "@/components/info-tip";
import { at, compact, DASH, dayLabel, days, weekdayLabel } from "@/lib/format";

interface Props {
  item: ItemView;
  shown: Projection;
}

const GAUGE_HEADROOM = 1.4;

function Gauge({ doh, min, max }: { doh: number; min: number; max: number }): ReactElement {
  const share = (value: number): string =>
    `${String(Math.max(0, Math.min(100, (value / (max * GAUGE_HEADROOM)) * 100)))}%`;
  return (
    <div className="gauge">
      <div className="band" style={{ left: share(min), right: `calc(100% - ${share(max)})` }} />
      <div className="mark" style={{ left: share(doh) }} />
    </div>
  );
}

function DaysOnHand({ shown }: { shown: Projection }): ReactElement {
  const now = at(shown.cells, 0);
  const known = now.doh !== null && now.min_doh !== null && now.max_doh !== null && now.max_doh > 0;
  return (
    <div className="card stat">
      <div className="l">
        Days on hand, end of this week{" "}
        <InfoTip text="Projected closing stock divided by effective daily demand. The band is this item's policy range." />
      </div>
      <div className="v">{days(now.doh)}</div>
      {known && <Gauge doh={now.doh ?? 0} min={now.min_doh ?? 0} max={now.max_doh ?? 0} />}
    </div>
  );
}

/** Four figures that frame the chart: stock today, days on hand, next supply, lowest point. */
export function StatTiles({ item, shown }: Props): ReactElement {
  const { summary } = shown;
  const { header } = item;
  const supplyWeek = summary.next_supply_week;
  return (
    <div className="stats">
      <div className="card stat">
        <div className="l">Unrestricted stock today</div>
        <div className="v">{compact(header.unrestricted)}</div>
        <div className="caption">
          {header.stock_date === null
            ? "No stock count found"
            : `Latest count, ${weekdayLabel(header.stock_date)}`}
        </div>
      </div>
      <DaysOnHand shown={shown} />
      <div className="card stat">
        <div className="l">Next counted supply</div>
        <div className="v">{supplyWeek === null ? DASH : compact(summary.next_supply_qty)}</div>
        <div className="caption">
          {supplyWeek === null
            ? "None in this horizon"
            : `Week of ${dayLabel(at(item.weeks, supplyWeek))}`}
        </div>
      </div>
      <div className="card stat">
        <div className="l">Lowest point</div>
        <div className={summary.min_closing <= 0 ? "v neg" : "v"}>
          {compact(summary.min_closing)}
        </div>
        <div className="caption">Week of {dayLabel(at(item.weeks, summary.min_closing_week))}</div>
      </div>
    </div>
  );
}
