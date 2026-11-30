import type { ReactElement } from "react";

import type { ProjectionContext } from "@/client/types.gen";
import { ChipMenu } from "@/components/chip-menu";
import { Assumptions } from "@/features/shell/components/assumptions";
import { filterValue, standardView, type ViewState, withFilter } from "@/lib/view";

interface Props {
  view: ViewState;
  context: ProjectionContext;
  onChange: (view: ViewState) => void;
}

interface FilterProps extends Props {
  dimension: string;
  label: string;
  all: string;
}

function FilterChip({ view, context, onChange, dimension, label, all }: FilterProps): ReactElement {
  const values = context.dimensions[dimension] ?? [];
  return (
    <ChipMenu<string | null>
      label={label}
      text={filterValue(view, dimension) ?? all}
      options={[{ value: null, label: all }, ...values.map((v) => ({ value: v, label: v }))]}
      onSelect={(value) => {
        onChange(withFilter(view, dimension, value));
      }}
    />
  );
}

function weeksText(weeks: number): string {
  return `${String(weeks)} weeks`;
}

/** Reads as a sentence: what is shown, where, and how far ahead. */
export function ScopeBar({ view, context, onChange }: Props): ReactElement {
  const standard = standardView(context);
  return (
    <div className="scope">
      <div className="wrap">
        <span className="lead">Showing</span>
        <FilterChip
          view={view}
          context={context}
          onChange={onChange}
          dimension="brand"
          label="Brand"
          all="All brands"
        />
        <span className="lead">in</span>
        <FilterChip
          view={view}
          context={context}
          onChange={onChange}
          dimension="region"
          label="Region"
          all="All regions"
        />
        <span className="lead">for the next</span>
        <ChipMenu
          label="Horizon"
          text={weeksText(view.weeks)}
          options={context.rules.horizon_choices.map((weeks) => ({
            value: weeks,
            label: weeksText(weeks),
          }))}
          onSelect={(weeks) => {
            onChange({ ...view, weeks });
          }}
        />
        <span className="spacer" />
        <Assumptions view={view} context={context} onChange={onChange} />
        <ChipMenu
          quiet
          label="Saved views"
          text="Saved views"
          options={[
            { value: standard.filters, label: "Standard view" },
            { value: {}, label: "Everything I can see" },
          ]}
          onSelect={(filters) => {
            onChange({ ...view, filters });
          }}
        />
      </div>
    </div>
  );
}
