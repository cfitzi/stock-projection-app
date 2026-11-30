import type { ReactElement } from "react";

/** A small "i" that explains a figure on hover or focus. */
export function InfoTip({ text }: { text: string }): ReactElement {
  return (
    <span className="info" tabIndex={0} role="note" aria-label={text} data-tip={text}>
      i
    </span>
  );
}
