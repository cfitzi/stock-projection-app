import type { RuleSet } from "@/client/types.gen";

// Alert codes as the API sends them. The rules behind them, and their
// thresholds, live in the backend (rules.py) and arrive as a RuleSet.
export const WITHIN_RANGE = 0;
export const ABOVE_MAXIMUM = 1;
export const BELOW_MINIMUM = 2;
export const CRITICALLY_LOW = 3;
export const STOCKOUT = 4;

/** Alerts from most to least urgent. */
export const ALERTS = [STOCKOUT, CRITICALLY_LOW, BELOW_MINIMUM, ABOVE_MAXIMUM] as const;

const LABELS = ["Within range", "Above maximum", "Below minimum", "Critically low", "Stockout"];

/** The name of an alert code. */
export function statusLabel(code: number): string {
  return LABELS[code] ?? "Unknown";
}

function weeksRunning(count: number): string {
  return `${String(count)}+ weeks`;
}

/** One line saying when an alert is raised, written from the rules in force. */
export function statusDescription(code: number, rules: RuleSet): string {
  const share = `${String(Math.round(rules.critical_share * 100))}%`;
  const texts = [
    "Inside the policy range for the whole horizon",
    `Over the maximum days on hand for ${weeksRunning(rules.above_weeks)}`,
    `Under the minimum days on hand for ${weeksRunning(rules.below_weeks)}`,
    `Under ${share} of the minimum days on hand for ${weeksRunning(rules.critical_weeks)}`,
    `Projected stock falls under ${String(rules.stockout_demand_days)} day of demand`,
  ];
  return texts[code] ?? "";
}
