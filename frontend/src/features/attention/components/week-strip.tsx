import type { ReactElement } from "react";

import { useAlerts } from "@/hooks/use-alerts";
import { addDays, DAYS_PER_WEEK, dayLabel, monthName } from "@/lib/format";

const SLOT_PX = 12;
const GAP_PX = 2;

/** One bar per week; its height and colour say how bad the week is. */
export function WeekStrip({ weeks, strip }: { weeks: string[]; strip: number[] }): ReactElement {
  const alerts = useAlerts();
  return (
    <div className="strip" role="img" aria-label="Week by week status">
      {strip.map((status, index) => (
        <i
          key={weeks[index]}
          className={`s${String(status)}`}
          title={`Week of ${dayLabel(weeks[index] ?? "")}: ${alerts.label(status)}`}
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
    const name = monthName(addDays(week, DAYS_PER_WEEK - 1));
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
