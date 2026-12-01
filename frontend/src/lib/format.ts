// How the app writes quantities, days and dates. One place, so every screen agrees.

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;
const MS_PER_DAY = 86_400_000;
/** Days in a week. */
export const DAYS_PER_WEEK = 7;
const THOUSAND = 1_000;
const MILLION = 1_000_000;
/** The minus sign, not a hyphen. */
export const MINUS = "−";
/** What the app writes where there is no figure. */
export const DASH = "–";

/** Returns the element at `index`, or throws: for positions the data guarantees. */
export function at<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new RangeError(`no element at position ${String(index)}`);
  }
  return item;
}

function oneDecimal(value: number): string {
  return value.toFixed(1).replace(/\.0$/, "");
}

/** Writes a quantity compactly: 950, 12.4k, 3.1m. */
export function compact(value: number): string {
  const size = Math.abs(value);
  const sign = value < 0 ? MINUS : "";
  if (size >= MILLION) {
    return `${sign}${oneDecimal(size / MILLION)}m`;
  }
  if (size >= THOUSAND) {
    return `${sign}${oneDecimal(size / THOUSAND)}k`;
  }
  return `${sign}${String(Math.round(size))}`;
}

/** Writes a quantity, or a dash when there is none. */
export function quantity(value: number): string {
  return value === 0 ? DASH : compact(value);
}

/** Whole days on hand for display. Stock cannot cover less than no days. */
export function wholeDays(value: number | null): string {
  return value === null ? DASH : String(Math.round(Math.max(0, value)));
}

/** Writes days on hand with its unit: "13 d". */
export function days(value: number | null): string {
  return value === null ? DASH : `${wholeDays(value)} d`;
}

function utc(iso: string): Date {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`);
}

/** Moves an ISO date by a number of days. */
export function addDays(iso: string, count: number): string {
  return new Date(utc(iso).getTime() + count * MS_PER_DAY).toISOString().slice(0, 10);
}

/** Names a day the way the app names weeks: "4 Jan". */
export function dayLabel(iso: string): string {
  const date = utc(iso);
  return `${String(date.getUTCDate())} ${at(MONTHS, date.getUTCMonth())}`;
}

/** Names a day with its weekday: "Sun 29 Nov". */
export function weekdayLabel(iso: string): string {
  return `${at(WEEKDAYS, utc(iso).getUTCDay())} ${dayLabel(iso)}`;
}

/** Names the month of a day: "Jan". */
export function monthName(iso: string): string {
  return at(MONTHS, utc(iso).getUTCMonth());
}

/** Names a month with its year: "Jan 2027". */
export function monthLabel(iso: string): string {
  return `${monthName(iso)} ${String(utc(iso).getUTCFullYear())}`;
}

/** The ISO week number of a day. */
export function isoWeek(iso: string): number {
  const date = utc(iso);
  const weekday = date.getUTCDay() === 0 ? DAYS_PER_WEEK : date.getUTCDay();
  date.setUTCDate(date.getUTCDate() + 4 - weekday);
  const yearStart = Date.UTC(date.getUTCFullYear(), 0, 1);
  return Math.ceil(((date.getTime() - yearStart) / MS_PER_DAY + 1) / DAYS_PER_WEEK);
}

/** The time of day of a moment, in the viewer's time zone: "08:40". */
export function clockTime(moment: string): string {
  const date = new Date(moment);
  const pad = (part: number): string => String(part).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Which of the `weeks` (their Mondays) a day falls in. Earlier days count as the first week. */
export function weekIndex(weeks: readonly string[], iso: string): number {
  const day = iso.slice(0, 10);
  let found = 0;
  weeks.forEach((week, index) => {
    if (week <= day) {
      found = index;
    }
  });
  return found;
}

/**
 * Reads what a planner typed into a quantity cell.
 *
 * Accepts 30000, 30k, 1.2m, or a change against `current` such as +10%.
 * Returns `null` for an empty cell and `undefined` for text that is no quantity.
 */
export function parseQuantity(text: string, current: number): number | null | undefined {
  const cleaned = text.trim().toLowerCase().replace(/[,\s]/g, "").replace(MINUS, "-");
  if (cleaned === "") {
    return null;
  }
  const relative = /^([+-]?\d*\.?\d+)%$/.exec(cleaned);
  if (relative) {
    return Math.max(0, current * (1 + Number(relative[1]) / 100));
  }
  const absolute = /^(\d*\.?\d+)([km])?$/.exec(cleaned);
  if (!absolute) {
    return undefined;
  }
  const scale = { k: THOUSAND, m: MILLION }[absolute[2] as "k" | "m"] as number | undefined;
  return Number(absolute[1]) * (scale ?? 1);
}
