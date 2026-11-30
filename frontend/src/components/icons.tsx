import type { ReactElement } from "react";

// Small line icons. Decorative: the control that holds one carries the label.

const line = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.6,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

export function ChevronDown(): ReactElement {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" {...line}>
      <path d="M3 4.5 6 7.5l3-3" />
    </svg>
  );
}

export function ArrowRight(): ReactElement {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" {...line}>
      <path d="M6 3.5 10.5 8 6 12.5" />
    </svg>
  );
}

export function ArrowLeft(): ReactElement {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" {...line}>
      <path d="M10 3.5 5.5 8 10 12.5" />
    </svg>
  );
}

export function Pencil(): ReactElement {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" {...line}>
      <path d="M8.2 1.6l2.2 2.2-6.3 6.3-2.7.5.5-2.7z" />
    </svg>
  );
}

export function Close(): ReactElement {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" {...line}>
      <path d="M2 2l10 10M12 2 2 12" />
    </svg>
  );
}

export function Magnifier(): ReactElement {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" {...line}>
      <circle cx="7" cy="7" r="4.5" />
      <path d="M10.5 10.5 14 14" />
    </svg>
  );
}
