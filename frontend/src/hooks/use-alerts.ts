import { createContext, useContext } from "react";

import type { AlertBook } from "@/lib/status";

/** The alerts the API states, provided once by the app shell. */
export const AlertsContext = createContext<AlertBook | null>(null);

/** The alerts the API states. Only works below the app shell's `AlertsContext`. */
export function useAlerts(): AlertBook {
  const alerts = useContext(AlertsContext);
  if (alerts === null) {
    throw new Error("useAlerts needs an AlertsContext above it");
  }
  return alerts;
}
