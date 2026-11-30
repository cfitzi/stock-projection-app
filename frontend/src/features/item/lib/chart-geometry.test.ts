import { describe, expect, it } from "vitest";

import {
  areaPath,
  bandPath,
  barPath,
  CHART,
  FLOW_BASELINE,
  flowScale,
  linePath,
  stockScale,
  weekAt,
} from "@/features/item/lib/chart-geometry";
import { itemView } from "@/testing/api";

const CELLS = itemView({ country_id: "DE", material_id: "7001026" }).baseline.cells;

describe("stock chart geometry", () => {
  it("fits every line, the policy range and a shortfall", () => {
    const scale = stockScale([CELLS]);

    expect(scale.hi).toBeGreaterThanOrEqual(144000);
    expect(scale.lo).toBeLessThan(-40000);
    expect(scale.ticks).toContain(0);
    expect(scale.y(scale.hi)).toBe(CHART.top);
    expect(scale.x(0)).toBeCloseTo(CHART.left + scale.slot / 2);
  });

  it("still has a scale when there is nothing to draw", () => {
    const scale = stockScale([[]]);

    expect(scale.hi).toBe(1);
    expect(scale.lo).toBe(0);
  });

  it("draws lines, the shortfall area and the policy band as paths", () => {
    const scale = stockScale([CELLS]);
    const closing = CELLS.map((cell) => cell.closing);

    expect(linePath(closing, scale).split(" L")).toHaveLength(4);
    expect(areaPath(closing, scale).endsWith("Z")).toBe(true);
    expect(areaPath([], scale).endsWith("Z")).toBe(true);
    expect(bandPath(CELLS, scale).startsWith("M")).toBe(true);
    expect(
      bandPath(
        CELLS.map((cell) => ({ ...cell, pol_min: null })),
        scale,
      ),
    ).toBe("");
  });

  it("scales bars from the baseline and rounds their tops", () => {
    const y = flowScale(CELLS, (cell) => cell.supply);

    expect(y(0)).toBe(FLOW_BASELINE);
    expect(y(84000)).toBeLessThan(y(30000));
    expect(barPath(10, 8, 40)).toContain("q");
    expect(flowScale([], () => 0)(0)).toBe(FLOW_BASELINE);
  });

  it("finds the week under a position, and none outside the plot", () => {
    const scale = stockScale([CELLS]);

    expect(weekAt(scale.x(2), scale, 4)).toBe(2);
    expect(weekAt(5, scale, 4)).toBeNull();
    expect(weekAt(CHART.width - 5, scale, 4)).toBeNull();
  });
});
