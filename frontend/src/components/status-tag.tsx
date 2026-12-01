import type { ReactElement } from "react";

import { StatusIcon } from "@/components/status-icon";
import { useAlerts } from "@/hooks/use-alerts";

/** An alert as icon and name. */
export function StatusTag({ status }: { status: number }): ReactElement {
  const alerts = useAlerts();
  return (
    <span className="status">
      <StatusIcon status={status} />
      {alerts.label(status)}
    </span>
  );
}
