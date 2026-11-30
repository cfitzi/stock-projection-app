import type { ReactElement } from "react";

interface Props {
  status: number;
  size?: number;
}

// Each alert has its own shape as well as its own colour, so it is never told
// by colour alone. Colours come from the --st-* tokens in app.css.
const SHAPES: readonly ReactElement[] = [
  <>
    <circle className="st-fill" cx="8" cy="8" r="7.5" />
    <path className="st-mark" d="M4.8 8.2l2.2 2.2 4.2-4.6" />
  </>,
  <>
    <circle className="st-fill" cx="8" cy="8" r="7.5" />
    <path className="st-mark" d="M8 11.5v-7M5 7.2l3-3 3 3" />
  </>,
  <>
    <path className="st-outline" d="M8 2.2 14.3 13.8H1.7z" />
    <path className="st-outline" d="M8 6.4v3.4" />
    <circle className="st-fill" cx="8" cy="11.8" r=".9" />
  </>,
  <>
    <path className="st-fill" d="M8 .8 15.6 14.6H.4z" />
    <path className="st-mark" d="M8 5.6v4.2" />
    <circle className="st-dot" cx="8" cy="12.2" r="1" />
  </>,
  <>
    <circle className="st-fill" cx="8" cy="8" r="7.5" />
    <path className="st-mark" d="M5 5l6 6M11 5l-6 6" />
  </>,
];

/** The icon of an alert code: check, arrow up, outlined triangle, filled triangle, cross. */
export function StatusIcon({ status, size = 16 }: Props): ReactElement {
  return (
    <svg
      className={`st-icon st-${String(status)}`}
      width={size}
      height={size}
      viewBox="0 0 16 16"
      aria-hidden="true"
    >
      {SHAPES[status]}
    </svg>
  );
}
