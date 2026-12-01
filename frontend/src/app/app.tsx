import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { type ReactElement, useMemo, useState } from "react";

import { getProjectionContextOptions } from "@/client/@tanstack/react-query.gen";
import type { Overview, ProjectionContext } from "@/client/types.gen";
import { ExportButton } from "@/components/export-button";
import { AttentionPage } from "@/features/attention/components/attention-page";
import { ExplorePage } from "@/features/explore/components/explore-page";
import { HealthStatus } from "@/features/health/components/health-status";
import { ItemPage, type Pager } from "@/features/item/components/item-page";
import { Freshness } from "@/features/shell/components/freshness";
import { ScopeBar } from "@/features/shell/components/scope-bar";
import { Search } from "@/features/shell/components/search";
import { TopBar } from "@/features/shell/components/top-bar";
import { AlertsContext } from "@/hooks/use-alerts";
import { at } from "@/lib/format";
import { itemKey } from "@/lib/item";
import { overviewOptions } from "@/lib/projection-api";
import { alertBook } from "@/lib/status";
import { readFlag, writeFlag } from "@/lib/storage";
import { standardView, toQuery, type ViewState } from "@/lib/view";
import { isActive, NO_WHAT_IF, type WhatIf } from "@/lib/what-if";

const COACH_SEEN = "stock-projection.coach-seen";

interface Target {
  country_id: string;
  material_id: string;
}

type Screen = { name: "attention" | "explore" } | { name: "item"; item: Target };

/** Where an open item sits in the worklist, so the planner can step to its neighbours. */
function pagerFor(
  overview: Overview | undefined,
  item: Target,
  onOpen: (item: Target) => void,
): Pager | null {
  const items = overview?.items ?? [];
  const position = items.findIndex((candidate) => itemKey(candidate) === itemKey(item));
  if (position < 0) {
    return null;
  }
  return {
    position: position + 1,
    total: items.length,
    onStep: (step) => {
      onOpen(at(items, (position + step + items.length) % items.length));
    },
  };
}

interface PagesProps {
  context: ProjectionContext;
  view: ViewState;
  screen: Screen;
  overview: Overview | undefined;
  onScreen: (screen: Screen) => void;
  onOpen: (item: Target) => void;
}

/** The screen that is showing. What-ifs and the first-visit hint live here, for the session. */
function Pages({ context, view, screen, overview, onScreen, onOpen }: PagesProps): ReactElement {
  const [whatIfs, setWhatIfs] = useState<Record<string, WhatIf>>({});
  const [coach, setCoach] = useState(() => !readFlag(COACH_SEEN));
  const query = toQuery(view);
  const exportScope = <ExportButton body={query} label="Export to Excel" />;
  if (screen.name === "item") {
    const key = itemKey(screen.item);
    return (
      <ItemPage
        key={key}
        query={query}
        context={context}
        item={screen.item}
        liveStatuses={view.statuses}
        uom={view.uom}
        whatIf={whatIfs[key] ?? NO_WHAT_IF}
        onWhatIf={(whatIf) => {
          setWhatIfs((current) => ({ ...current, [key]: whatIf }));
        }}
        onBack={() => {
          onScreen({ name: "attention" });
        }}
        pager={pagerFor(overview, screen.item, onOpen)}
      />
    );
  }
  if (screen.name === "explore") {
    return <ExplorePage query={query} context={context} onOpen={onOpen} actions={exportScope} />;
  }
  const active = Object.entries(whatIfs).filter(([, whatIf]) => isActive(whatIf));
  return (
    <AttentionPage
      query={query}
      whatIfs={new Set(active.map(([key]) => key))}
      coach={coach}
      onDismissCoach={() => {
        writeFlag(COACH_SEEN);
        setCoach(false);
      }}
      onOpen={onOpen}
      onExplore={() => {
        onScreen({ name: "explore" });
      }}
      actions={exportScope}
    />
  );
}

/** The app once the context is known: one view of the data and one screen at a time. */
function Workspace({ context }: { context: ProjectionContext }): ReactElement {
  const [view, setView] = useState(() => standardView(context));
  const [screen, setScreen] = useState<Screen>({ name: "attention" });
  const query = toQuery(view);
  const overview = useQuery(overviewOptions(query));
  const alerts = useMemo(() => alertBook(context.alerts), [context.alerts]);
  const open = (item: Target): void => {
    setScreen({
      name: "item",
      item: { country_id: item.country_id, material_id: item.material_id },
    });
    window.scrollTo(0, 0);
  };
  return (
    <AlertsContext value={alerts}>
      <TopBar
        screen={screen.name === "explore" ? "explore" : "attention"}
        attention={overview.data?.items.length ?? null}
        email={context.access.email}
        onNavigate={(name) => {
          setScreen({ name });
        }}
      >
        <Search query={query} onOpen={open} />
        <Freshness
          context={context}
          readAt={overview.data?.read_at ?? null}
          footer={<HealthStatus />}
        />
      </TopBar>
      <ScopeBar view={view} context={context} onChange={setView} />
      <main>
        <div className="wrap">
          <Pages
            context={context}
            view={view}
            screen={screen}
            overview={overview.data}
            onScreen={setScreen}
            onOpen={open}
          />
        </div>
      </main>
      {context.data_source === "demo" && (
        <div className="draftbar" role="note">
          Demo data. Not connected to the gold layer.
        </div>
      )}
    </AlertsContext>
  );
}

/** Loads who is asking and what they may see, then opens the workspace. */
function Shell(): ReactElement {
  const context = useQuery(getProjectionContextOptions());
  if (context.isPending) {
    return (
      <p className="state" role="status">
        Opening Stock Projection…
      </p>
    );
  }
  if (context.isError) {
    return (
      <div className="state" role="alert">
        <h2>Stock Projection could not be opened</h2>
        Your data access could not be checked, or the data could not be read. Try again in a moment;
        if it stays like this, ask the SCCT data owners.
      </div>
    );
  }
  if (context.data.access.countries === 0) {
    return (
      <div className="state" role="alert">
        <h2>You do not have access to any countries yet</h2>
        Access follows row-level security in the gold layer. Ask the SCCT data owners to add you to
        the user-access list.
      </div>
    );
  }
  return <Workspace context={context.data} />;
}

/** Composition root: the only place that knows which features exist. */
export function App(): ReactElement {
  // Created in state, not at module scope, so each mounted app (and each
  // test) owns its cache instead of sharing one across the process.
  const [queryClient] = useState(
    // A failed read is shown at once rather than retried behind a spinner:
    // the planner sees what is wrong and can reload.
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <Shell />
    </QueryClientProvider>
  );
}
