import { type MouseEvent, type ReactElement, useState } from "react";

import type { ItemView, Projection, WeekCell } from "@/client/types.gen";
import { InfoTip } from "@/components/info-tip";
import { StatusTag } from "@/components/status-tag";
import {
  areaPath,
  bandPath,
  barPath,
  CHART,
  FLOW_BASELINE,
  flowScale,
  linePath,
  type Scale,
  stockScale,
  weekAt,
} from "@/features/item/lib/chart-geometry";
import { useAlerts } from "@/hooks/use-alerts";
import { at, compact, dayLabel, isoWeek, quantity, wholeDays } from "@/lib/format";

interface Props {
  item: ItemView;
  /** The projection drawn as the main line: the what-if when there is one. */
  shown: Projection;
}

const LABEL_EVERY = 2;
const BAR_SHARE = 0.32;
// The tooltip stays this far from the right edge, in percent of the chart width.
const TIP_MAX_LEFT_PCT = 78;

function Grid({ scale }: { scale: Scale }): ReactElement {
  const right = CHART.width - CHART.right;
  return (
    <>
      {scale.ticks.map((tick) => (
        <g key={tick}>
          <line
            className={Math.abs(tick) < 1 ? "zero" : "grid"}
            x1={CHART.left}
            x2={right}
            y1={scale.y(tick)}
            y2={scale.y(tick)}
          />
          <text x={CHART.left - 8} y={scale.y(tick) + 4} textAnchor="end">
            {compact(tick)}
          </text>
        </g>
      ))}
    </>
  );
}

function Range({ cells, scale }: { cells: WeekCell[]; scale: Scale }): ReactElement | null {
  const last = cells.findLast((cell) => cell.pol_min !== null && cell.pol_max !== null);
  if (last?.pol_min == null || last.pol_max == null) {
    return null;
  }
  const x = CHART.width - CHART.right + 8;
  return (
    <>
      <path className="band" d={bandPath(cells, scale)} />
      <text className="dark" x={x} y={scale.y(last.pol_max) + 4}>
        Max {wholeDays(last.max_doh)} d
      </text>
      <text className="dark" x={x} y={scale.y(last.pol_min) + 4}>
        Min {wholeDays(last.min_doh)} d
      </text>
    </>
  );
}

function WeekLabels({ weeks, scale }: { weeks: string[]; scale: Scale }): ReactElement {
  return (
    <>
      {weeks.map((week, index) =>
        index % LABEL_EVERY === 0 ? (
          <text key={week} x={scale.x(index)} y={CHART.height - 6} textAnchor="middle">
            {dayLabel(week)}
          </text>
        ) : null,
      )}
    </>
  );
}

// Counted supply is the API's figure: orders, plus purchase requisitions when they count.
const counted = (cell: WeekCell): number => cell.counted;

function Flows({ item, shown, scale }: Props & { scale: Scale }): ReactElement {
  const y = flowScale(shown.cells, counted);
  const width = Math.max(4, Math.min(11, scale.slot * BAR_SHARE));
  return (
    <svg
      viewBox={`0 0 ${String(CHART.width)} ${String(CHART.flowsHeight)}`}
      role="img"
      aria-label="Supply and demand per week"
    >
      <text x={CHART.left} y={11}>
        Supply and demand per week
      </text>
      <line
        className="base"
        x1={CHART.left}
        x2={CHART.width - CHART.right}
        y1={FLOW_BASELINE}
        y2={FLOW_BASELINE}
      />
      {shown.cells.map((cell, week) => (
        <g key={at(item.weeks, week)}>
          {counted(cell) > 0 && (
            <path
              className="supply"
              d={barPath(scale.x(week) - width - 1, width, y(counted(cell)))}
            />
          )}
          {cell.not_counted > 0 && (
            <rect
              className="uncounted"
              x={scale.x(week) - width - 0.25}
              y={y(counted(cell) + cell.not_counted)}
              width={width - 1.5}
              height={Math.max(2, y(counted(cell)) - y(counted(cell) + cell.not_counted) - 2)}
              rx={2.5}
            />
          )}
          {cell.demand > 0 && (
            <path className="demand" d={barPath(scale.x(week) + 1, width, y(cell.demand))} />
          )}
        </g>
      ))}
    </svg>
  );
}

function Tip({ item, shown, week, scale }: Props & { week: number; scale: Scale }): ReactElement {
  const cell = at(shown.cells, week);
  const live = at(item.baseline.cells, week);
  // Just right of the week's slot.
  const right = scale.x(week) + scale.slot / 2;
  const left = `${String(Math.min(TIP_MAX_LEFT_PCT, (right / CHART.width) * 100))}%`;
  return (
    <div className="tip" style={{ display: "block", left, top: 18 }} role="status">
      <b>
        Week of {dayLabel(at(item.weeks, week))} · W{isoWeek(at(item.weeks, week))}
      </b>
      <div>
        <span>Closing stock</span>
        <span className={cell.closing <= 0 ? "neg" : undefined}>{compact(cell.closing)}</span>
      </div>
      {item.what_if !== null && (
        <div>
          <span>On live data</span>
          <span>{compact(live.closing)}</span>
        </div>
      )}
      <div>
        <span>Days on hand</span>
        <span>{wholeDays(cell.doh)}</span>
      </div>
      <div>
        <span>Supply counted</span>
        <span>{quantity(cell.supply)}</span>
      </div>
      <div>
        <span>Not counted</span>
        <span>{quantity(cell.not_counted)}</span>
      </div>
      <div>
        <span>Demand</span>
        <span>{compact(cell.demand)}</span>
      </div>
      <div className="tip-status">
        <StatusTag status={cell.status} />
      </div>
    </div>
  );
}

function Keys({ whatIf }: { whatIf: boolean }): ReactElement {
  return (
    <div className="keys">
      <span>
        <i className="sw" />
        {whatIf ? "What-if" : "Projected stock"}
      </span>
      {whatIf && (
        <span>
          <i className="sw dash" />
          Live data
        </span>
      )}
      <span>
        <i className="sw band" />
        Policy range
      </span>
      <span>
        <i className="sw bar" />
        Supply counted
      </span>
      <span>
        <i className="sw bar hol" />
        Not counted
      </span>
      <span>
        <i className="sw bar dem" />
        Demand
      </span>
    </div>
  );
}

/** Projected stock against the policy range, with supply and demand per week below. */
export function StockChart({ item, shown }: Props): ReactElement {
  const alerts = useAlerts();
  const stockout = alerts.code("stockout");
  const [hovered, setHovered] = useState<number | null>(null);
  const whatIf = item.what_if !== null;
  const scale = stockScale([shown.cells, item.baseline.cells]);
  const closing = shown.cells.map((cell) => cell.closing);
  const onMove = (event: MouseEvent<HTMLDivElement>): void => {
    const box = event.currentTarget.getBoundingClientRect();
    const position = ((event.clientX - box.left) / Math.max(1, box.width)) * CHART.width;
    setHovered(weekAt(position, scale, shown.cells.length));
  };
  return (
    <div className="card chart-card">
      <div className="chart-top">
        <h3>Projected stock</h3>
        <InfoTip text="Closing stock = today's unrestricted stock, plus supply counted, minus demand, week by week." />
        <Keys whatIf={whatIf} />
      </div>
      <div
        className="chart"
        onMouseMove={onMove}
        onMouseLeave={() => {
          setHovered(null);
        }}
      >
        <svg
          viewBox={`0 0 ${String(CHART.width)} ${String(CHART.height)}`}
          role="img"
          aria-label="Projected closing stock by week against the policy range"
        >
          <Range cells={shown.cells} scale={scale} />
          <Grid scale={scale} />
          <clipPath id="below-zero">
            <rect x={CHART.left} y={scale.y(0)} width={CHART.width} height={CHART.height} />
          </clipPath>
          <path className="short" d={areaPath(closing, scale)} clipPath="url(#below-zero)" />
          {whatIf && (
            <path
              className="live"
              d={linePath(
                item.baseline.cells.map((c) => c.closing),
                scale,
              )}
            />
          )}
          <path className="stock" d={linePath(closing, scale)} />
          {shown.cells.map((cell, week) =>
            cell.status === stockout ? (
              <circle
                key={at(item.weeks, week)}
                className="out"
                cx={scale.x(week)}
                cy={scale.y(cell.closing)}
                r={5}
              />
            ) : null,
          )}
          <WeekLabels weeks={item.weeks} scale={scale} />
          {hovered !== null && (
            <line
              className="cross"
              x1={scale.x(hovered)}
              x2={scale.x(hovered)}
              y1={CHART.top}
              y2={CHART.height - CHART.bottom}
            />
          )}
        </svg>
        <Flows item={item} shown={shown} scale={scale} />
        {hovered !== null && <Tip item={item} shown={shown} week={hovered} scale={scale} />}
      </div>
    </div>
  );
}
