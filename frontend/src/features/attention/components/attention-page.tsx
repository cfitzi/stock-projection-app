import { useQuery } from "@tanstack/react-query";
import { type ReactElement, type ReactNode, useState } from "react";

import type { ItemRef, Overview, ProjectionQuery } from "@/client/types.gen";
import { StatusIcon } from "@/components/status-icon";
import { StatusTag } from "@/components/status-tag";
import { AttentionList } from "@/features/attention/components/attention-list";
import { Coach } from "@/features/attention/components/coach";
import { useAlerts } from "@/hooks/use-alerts";
import { at, dayLabel } from "@/lib/format";
import { overviewOptions } from "@/lib/projection-api";

interface Props {
  query: ProjectionQuery;
  /** Items with an open what-if, by item key. */
  whatIfs: ReadonlySet<string>;
  /** Whether the three first-visit steps are still shown. */
  coach: boolean;
  onDismissCoach: () => void;
  onOpen: (item: ItemRef) => void;
  onExplore: () => void;
  /** The export button, composed by the app shell. */
  actions: ReactNode;
}

interface TilesProps {
  overview: Overview;
  only: number | null;
  onPick: (status: number | null) => void;
}

function Tiles({ overview, only, onPick }: TilesProps): ReactElement {
  const alerts = useAlerts();
  const calm = at(overview.counts, alerts.code("none"));
  return (
    <div className="tiles">
      <button
        type="button"
        className="tile"
        aria-pressed={only === null}
        onClick={() => {
          onPick(null);
        }}
      >
        <span className="status">All that need attention</span>
        <span className="n">{overview.items.length}</span>
        <span className="d">{calm} more are within range</span>
      </button>
      {alerts.urgent.map((status) => (
        <button
          type="button"
          className="tile"
          key={status}
          aria-pressed={only === status}
          onClick={() => {
            onPick(status);
          }}
        >
          <StatusTag status={status} />
          <span className="n">{at(overview.counts, status)}</span>
          <span className="d">{alerts.description(status)}</span>
        </button>
      ))}
    </div>
  );
}

function Heading({ overview, actions }: { overview: Overview; actions: ReactNode }): ReactElement {
  const last = overview.weeks.at(-1);
  return (
    <div className="att-head">
      <div>
        <h1 className="h-page">
          {overview.items.length} of {overview.total_items} items need attention
        </h1>
        <p className="h-sub">
          Projected on today&apos;s stock and counted supply, week by week
          {last === undefined ? "" : ` until the week of ${dayLabel(last)}`}
        </p>
      </div>
      {actions}
    </div>
  );
}

/** The landing screen: what needs attention in the scope, most urgent first. */
export function AttentionPage(props: Props): ReactElement {
  const alerts = useAlerts();
  const overview = useQuery(overviewOptions(props.query));
  const [only, setOnly] = useState<number | null>(null);
  if (overview.isPending) {
    return (
      <p className="state" role="status">
        Projecting stock…
      </p>
    );
  }
  if (overview.isError) {
    return (
      <p className="state" role="alert">
        The projection could not be loaded.
      </p>
    );
  }
  const none = alerts.code("none");
  const calm = at(overview.data.counts, none);
  return (
    <>
      {props.coach && <Coach onDismiss={props.onDismissCoach} />}
      <Heading overview={overview.data} actions={props.actions} />
      <Tiles overview={overview.data} only={only} onPick={setOnly} />
      <AttentionList
        overview={overview.data}
        only={only}
        whatIfs={props.whatIfs}
        onOpen={props.onOpen}
      />
      <div className="card rest">
        <span className="status">
          <StatusIcon status={none} />
          {calm} items stay within their policy range for the whole horizon
        </span>
        <button type="button" className="link" onClick={props.onExplore}>
          See everything in Explore
        </button>
      </div>
    </>
  );
}
