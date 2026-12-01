import type { Alert } from "@/client/types.gen";

// The alerts, their codes, labels and descriptions come from the API
// (rules.py, through /projection/context). The frontend names an alert by its
// key only, which the generated client types.

/** The name the frontend refers to an alert by. */
export type AlertKey = Alert["key"];

/** Looks up what the API says about each alert. */
export interface AlertBook {
  /** The code the API sends for an alert. */
  code: (key: AlertKey) => number;
  /** The name of an alert code. */
  label: (code: number) => string;
  /** One line saying when an alert is raised, written from the rules in force. */
  description: (code: number) => string;
  /** Alert codes from most to least urgent, without "no alert". */
  urgent: readonly number[];
}

/** Builds the lookups from the alerts the API states. */
export function alertBook(alerts: readonly Alert[]): AlertBook {
  const byCode = new Map(alerts.map((alert) => [alert.code, alert]));
  const byKey = new Map(alerts.map((alert) => [alert.key, alert]));
  const none = byKey.get("none")?.code;
  return {
    code: (key) => {
      const alert = byKey.get(key);
      if (alert === undefined) {
        throw new RangeError(`the API states no alert "${key}"`);
      }
      return alert.code;
    },
    label: (code) => byCode.get(code)?.label ?? "Unknown",
    description: (code) => byCode.get(code)?.description ?? "",
    urgent: alerts
      .map((alert) => alert.code)
      .filter((code) => code !== none)
      .sort((left, right) => right - left),
  };
}
