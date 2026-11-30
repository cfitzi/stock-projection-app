import type { WeekCell } from "@/client/types.gen";

// Where things sit in the stock chart. Both drawings share one coordinate
// system 1000 units wide, scaled to the card by the SVG viewBox.

export const CHART = {
  width: 1000,
  height: 290,
  flowsHeight: 92,
  left: 48,
  right: 70,
  top: 14,
  bottom: 26,
} as const;

const HEADROOM = 1.12;
const TICKS = 6;
const NICE_STEPS = [1, 2, 2.5, 5, 10];
const FLOW_TOP = 30;
const FLOW_BASE = CHART.flowsHeight - 18;

/** A number as SVG path text. */
export function px(value: number): string {
  return value.toFixed(1);
}

export interface Scale {
  slot: number;
  lo: number;
  hi: number;
  x: (week: number) => number;
  y: (value: number) => number;
  ticks: number[];
}

function niceStep(span: number): number {
  const raw = span / TICKS;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  return (NICE_STEPS.find((step) => step * magnitude >= raw) ?? 10) * magnitude;
}

/** The scale of the stock chart: wide enough for every line and the policy range. */
export function stockScale(series: readonly (readonly WeekCell[])[]): Scale {
  const cells = series.flat();
  const tops = cells.flatMap((cell) => [cell.closing, (cell.pol_max ?? 0) * HEADROOM]);
  const hi = Math.max(1, ...tops);
  const lo = Math.min(0, ...cells.map((cell) => cell.closing)) * HEADROOM;
  const weeks = Math.max(1, ...series.map((one) => one.length));
  const slot = (CHART.width - CHART.left - CHART.right) / weeks;
  const step = niceStep(hi - lo);
  const ticks = [];
  for (let tick = Math.ceil(lo / step) * step; tick <= hi; tick += step) {
    ticks.push(tick);
  }
  return {
    slot,
    lo,
    hi,
    ticks,
    x: (week) => CHART.left + (week + 0.5) * slot,
    y: (value) =>
      CHART.top + ((hi - value) / (hi - lo)) * (CHART.height - CHART.top - CHART.bottom),
  };
}

/** A line through one value per week. */
export function linePath(values: readonly number[], scale: Scale): string {
  return values
    .map((value, week) => `${week === 0 ? "M" : "L"}${px(scale.x(week))} ${px(scale.y(value))}`)
    .join(" ");
}

/** The area between a line and zero, for shading a shortfall. */
export function areaPath(values: readonly number[], scale: Scale): string {
  const zero = px(scale.y(0));
  const last = Math.max(0, values.length - 1);
  return `M${px(scale.x(0))} ${zero} ${linePath(values, scale).replace("M", "L")} L${px(scale.x(last))} ${zero} Z`;
}

/** The policy range as a band, through the weeks that have a policy. Empty without any. */
export function bandPath(cells: readonly WeekCell[], scale: Scale): string {
  const points = cells.flatMap((cell, week) =>
    cell.pol_min === null || cell.pol_max === null
      ? []
      : [{ x: scale.x(week), top: scale.y(cell.pol_max), bottom: scale.y(cell.pol_min) }],
  );
  if (points.length === 0) {
    return "";
  }
  const upper = points.map((p, i) => `${i === 0 ? "M" : "L"}${px(p.x)} ${px(p.top)}`);
  const lower = [...points].reverse().map((p) => `L${px(p.x)} ${px(p.bottom)}`);
  return [...upper, ...lower, "Z"].join(" ");
}

/** The height scale of the supply and demand bars under the chart. */
export function flowScale(
  cells: readonly WeekCell[],
  counted: (cell: WeekCell) => number,
): Scale["y"] {
  const top = Math.max(
    1,
    ...cells.map((cell) => Math.max(counted(cell) + cell.not_counted, cell.demand)),
  );
  return (value) => FLOW_BASE - (value / top) * (FLOW_BASE - FLOW_TOP);
}

/** A bar with rounded top corners, standing on the baseline of the bars. */
export function barPath(x: number, width: number, top: number): string {
  const radius = Math.min(3, width / 2, Math.max(0, FLOW_BASE - top));
  return [
    `M${px(x)} ${px(FLOW_BASE)}`,
    `V${px(top + radius)}`,
    `q0 ${px(-radius)} ${px(radius)} ${px(-radius)}`,
    `h${px(width - 2 * radius)}`,
    `q${px(radius)} 0 ${px(radius)} ${px(radius)}`,
    `V${px(FLOW_BASE)} Z`,
  ].join(" ");
}

export const FLOW_BASELINE = FLOW_BASE;

/** Which week a horizontal position in the chart's coordinates falls in, or `null`. */
export function weekAt(position: number, scale: Scale, weeks: number): number | null {
  const week = Math.floor((position - CHART.left) / scale.slot);
  return week >= 0 && week < weeks ? week : null;
}
