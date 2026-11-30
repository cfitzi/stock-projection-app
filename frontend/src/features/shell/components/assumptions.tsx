import { type ReactElement, type ReactNode, useRef, useState } from "react";

import type { ProjectionContext } from "@/client/types.gen";
import { ChipMenu } from "@/components/chip-menu";
import { ChevronDown } from "@/components/icons";
import { Segmented } from "@/components/segmented";
import { useDismiss } from "@/hooks/use-dismiss";
import { changedAssumptions, type ViewState, withStandardAssumptions } from "@/lib/view";

interface Props {
  view: ViewState;
  context: ProjectionContext;
  onChange: (view: ViewState) => void;
}

function Setting(props: { name: string; hint: string; children: ReactNode }): ReactElement {
  return (
    <div className="set">
      <b>{props.name}</b>
      <small>{props.hint}</small>
      <div className="val">{props.children}</div>
    </div>
  );
}

function toggled(statuses: string[], name: string): string[] {
  return statuses.includes(name) ? statuses.filter((s) => s !== name) : [...statuses, name];
}

function SupplyCounted({ view, context, onChange }: Props): ReactElement {
  const [open, setOpen] = useState(false);
  return (
    <div className="set">
      <b>Supply counted</b>
      <small>Standard: confirmed and completed orders. Unconfirmed orders are left out</small>
      <div className="val">
        <button
          type="button"
          className="chip"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open);
          }}
        >
          {view.statuses.length} of {context.status_groups.length} statuses <ChevronDown />
        </button>
      </div>
      {open && (
        <div className="statuses">
          {context.status_groups.map((group) => (
            <label className="check" key={group.name}>
              <input
                type="checkbox"
                checked={view.statuses.includes(group.name)}
                onChange={() => {
                  onChange({ ...view, statuses: toggled(view.statuses, group.name) });
                }}
              />
              {group.name}
              {!group.counted_by_default && <small>off by default</small>}
            </label>
          ))}
        </div>
      )}
    </div>
  );
}

function Panel({ view, context, onChange }: Props): ReactElement {
  const changed = changedAssumptions(view, context);
  return (
    <div className="pop" role="dialog" aria-label="Assumptions">
      <h3>Assumptions</h3>
      <p className="sub">How the projection is calculated. Most people never change these.</p>
      <Setting
        name="Demand comes from"
        hint="Standard: policy daily demand times the days left in each period"
      >
        <Segmented
          label="Demand comes from"
          value={view.demand_basis}
          options={[
            { value: "policy", label: "Policy" },
            { value: "forecast", label: "Forecast" },
          ]}
          onChange={(demand_basis) => {
            onChange({ ...view, demand_basis });
          }}
        />
      </Setting>
      <SupplyCounted view={view} context={context} onChange={onChange} />
      <Setting name="Purchase requisitions" hint="Counted on their expected availability date">
        <Segmented
          label="Purchase requisitions"
          value={view.include_purchase_reqs ? "counted" : "left out"}
          options={[
            { value: "counted", label: "Counted" },
            { value: "left out", label: "Left out" },
          ]}
          onChange={(choice) => {
            onChange({ ...view, include_purchase_reqs: choice === "counted" });
          }}
        />
      </Setting>
      <Setting name="Forecast version" hint="Used for demand when you pick Forecast">
        <ChipMenu
          label="Forecast version"
          text={view.version?.label ?? "None on offer"}
          options={context.versions.map((version) => ({ value: version, label: version.label }))}
          onSelect={(version) => {
            onChange({ ...view, version });
          }}
        />
      </Setting>
      <Setting name="Unit" hint="Unit of measure for all quantities">
        <Segmented
          label="Unit"
          value={view.uom}
          options={(context.rules.uoms as ViewState["uom"][]).map((uom) => ({
            value: uom,
            label: uom,
          }))}
          onChange={(uom) => {
            onChange({ ...view, uom });
          }}
        />
      </Setting>
      <div className="pop-foot">
        <span className="caption">
          {changed === 0 ? "All standard." : `${String(changed)} changed from standard.`}
        </span>
        <button
          type="button"
          className="btn ghost small"
          disabled={changed === 0}
          onClick={() => {
            onChange(withStandardAssumptions(view, context));
          }}
        >
          Back to standard
        </button>
      </div>
    </div>
  );
}

/** One place for every setting of the calculation, closed unless asked for. */
export function Assumptions(props: Props): ReactElement {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(ref, open, () => {
    setOpen(false);
  });
  const changed = changedAssumptions(props.view, props.context);
  return (
    <div className="pop-anchor" ref={ref}>
      <button
        type="button"
        className="chip quiet"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
        }}
      >
        Assumptions: {changed === 0 ? "standard" : <span className="tag">{changed} changed</span>}{" "}
        <ChevronDown />
      </button>
      {open && <Panel {...props} />}
    </div>
  );
}
