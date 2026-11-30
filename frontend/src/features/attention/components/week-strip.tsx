import type { ReactElement } from "react";

import { dayLabel, monthName } from "@/lib/format";
import { statusLabel } from "@/lib/status";

const SLOT_PX = 12;
const GAP_PX = 2;

/** One bar per week; its height and colour say how bad the week is. */
export function WeekStrip({ weeks, strip }: { weeks: string[]; strip: number[] }): ReactElement {
  return (
    <div className="strip" role="img" aria-label="Week by week status">
      {strip.map((status, index) => (
        <i
          key={weeks[index]}
          className={`s${String(status)}`}
          title={`Week of ${dayLabel(weeks[index] ?? "")}: ${statusLabel(status)}`}
        />
      ))}
    </div>
  );
}

/** Month names above the strips, each as wide as its weeks. */
export function MonthsHeader({ weeks }: { weeks: string[] }): ReactElement {
  const months: { name: string; weeks: number }[] = [];
  for (const week of weeks) {
    // A week belongs to the month its Sunday falls in.
    const name = monthName(new Date(Date.parse(week) + 6 * 86_400_000).toISOString());
    const last = months.at(-1);
    if (last?.name === name) {
      last.weeks += 1;
    } else {
      months.push({ name, weeks: 1 });
    }
  }
  return (
    <div className="months">
      {months.map((month, index) => (
        <span
          key={`${month.name}${String(index)}`}
          style={{ width: month.weeks * SLOT_PX - GAP_PX }}
        >
          {month.name}
        </span>
      ))}
    </div>
  );
}
