import type { ReactElement, ReactNode } from "react";

import type { ItemView, Projection } from "@/client/types.gen";
import { StatusIcon } from "@/components/status-icon";

interface Props {
  item: ItemView;
  shown: Projection;
  /** The buttons beside the sentence, composed by the page. */
  actions: ReactNode;
}

function lowerFirst(text: string): string {
  return text.charAt(0).toLowerCase() + text.slice(1);
}

/** What the projection amounts to, in one sentence the API writes. */
export function Verdict({ item, shown, actions }: Props): ReactElement {
  const { summary } = shown;
  return (
    <div className={`card verdict st-${String(summary.worst)}`}>
      <div className="ic">
        <StatusIcon status={summary.worst} size={24} />
      </div>
      <div>
        <h2>
          {summary.headline}
          {item.what_if !== null && <span className="tagw">What-if</span>}
        </h2>
        <p>{summary.detail}</p>
        {item.what_if !== null && (
          <div className="was">On live data: {lowerFirst(item.baseline.summary.headline)}.</div>
        )}
      </div>
      <div className="acts">{actions}</div>
    </div>
  );
}
