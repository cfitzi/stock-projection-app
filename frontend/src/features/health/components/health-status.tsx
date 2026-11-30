import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";

import { getHealthOptions } from "@/client/@tanstack/react-query.gen";

/** Shows whether the API answers, and which build is serving. */
export function HealthStatus(): ReactElement {
  const health = useQuery(getHealthOptions());

  if (health.isPending) {
    return <p role="status">Checking the API…</p>;
  }
  if (health.isError) {
    // The failure detail stays out of the UI: the client rejects with the raw
    // response body, which is for logs and devtools, not for end users.
    return <p role="alert">The API is not responding.</p>;
  }
  return <p role="status">API is up, version {health.data.version}.</p>;
}
