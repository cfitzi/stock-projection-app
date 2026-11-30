import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ReactElement, type ReactNode, useRef, useState } from "react";

import { reloadDataMutation } from "@/client/@tanstack/react-query.gen";
import type { ProjectionContext } from "@/client/types.gen";
import { useDismiss } from "@/hooks/use-dismiss";
import { clockTime, weekdayLabel } from "@/lib/format";

interface Props {
  context: ProjectionContext;
  /** When the projection's data was read; `null` until the first answer. */
  readAt: string | null;
  /** Shown at the foot of the popover: the app shell passes the API status. */
  footer: ReactNode;
}

function pillText(context: ProjectionContext, readAt: string | null): string {
  if (context.data_source === "demo") {
    return "Demo data";
  }
  return readAt === null ? "Reading data" : `Data read ${clockTime(readAt)}`;
}

function Details({ context, readAt, footer }: Props): ReactElement {
  const queryClient = useQueryClient();
  const reload = useMutation({
    ...reloadDataMutation(),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const { access, freshness, rules } = context;
  return (
    <div className="pop" role="dialog" aria-label="Data freshness">
      <h3>Data freshness</h3>
      <p className="sub">
        {readAt === null ? "Not read yet. " : `Read from the gold layer at ${clockTime(readAt)}. `}
        The app re-reads every {rules.refresh_minutes} minutes.
      </p>
      {freshness.tables.map((table) => (
        <div className="fresh-row" key={table.label}>
          <span>{table.label}</span>
          <span>
            {weekdayLabel(table.last_altered)} {clockTime(table.last_altered)}
          </span>
        </div>
      ))}
      <div className="fresh-row">
        <span>Your access</span>
        <span>
          {access.countries} countries, read as {access.querying_as}
        </span>
      </div>
      <div className="pop-foot">
        <span className="caption">{footer}</span>
        <button
          type="button"
          className="btn ghost small"
          disabled={reload.isPending}
          onClick={() => {
            reload.mutate({});
          }}
        >
          Reload now
        </button>
      </div>
    </div>
  );
}

/** Says how fresh the data is, and lets the planner re-read it. */
export function Freshness(props: Props): ReactElement {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(ref, open, () => {
    setOpen(false);
  });
  return (
    <div className="pop-anchor" ref={ref}>
      <button
        type="button"
        className="pill"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <span className="dot" />
        {pillText(props.context, props.readAt)}
      </button>
      {open && <Details {...props} />}
    </div>
  );
}
