import type { ReactElement } from "react";

import { StatusIcon } from "@/components/status-icon";
import { statusLabel } from "@/lib/status";

/** An alert as icon and name. */
export function StatusTag({ status }: { status: number }): ReactElement {
  return (
    <span className="status">
      <StatusIcon status={status} />
      {statusLabel(status)}
    </span>
  );
}
