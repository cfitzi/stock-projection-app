import { type ReactElement, useState } from "react";

import type { ItemView, Projection, WeekCell } from "@/client/types.gen";
import { Pencil } from "@/components/icons";
import { EditableCell } from "@/features/item/components/editable-cell";
import { countWeek, fillDemand, typeDemand, typeSupply } from "@/features/item/lib/edit";
import { at, compact, DASH, dayLabel, parseQuantity, quantity, wholeDays } from "@/lib/format";
import type { WhatIf } from "@/lib/what-if";

interface Props {
  item: ItemView;
  shown: Projection;
  whatIf: WhatIf;
  /** How many changes the what-if holds. */
  changes: number;
  onWhatIf: (whatIf: WhatIf) => void;
  onReview: () => void;
}

type Row = "demand" | "supply";
interface Editing {
  row: Row;
  week: number;
}

function differs(left: number, right: number): boolean {
  return Math.round(left) !== Math.round(right);
}

function Group({ name, weeks }: { name: string; weeks: number }): ReactElement {
  return (
    <tr className="grp">
      <td className="sticky">{name}</td>
      <td colSpan={weeks} />
    </tr>
  );
}

function PlainRow(props: { name: string; cells: (string | ReactElement)[] }): ReactElement {
  return (
    <tr>
      <td className="sticky">{props.name}</td>
      {props.cells.map((cell, week) => (
        <td key={String(week)} className="muted">
          {cell}
        </td>
      ))}
    </tr>
  );
}

interface EditRowProps extends Props {
  row: Row;
  name: string;
  editing: Editing | null;
  onEdit: (editing: Editing | null) => void;
  onTyped: (row: Row, week: number) => void;
}

function EditRow(props: EditRowProps): ReactElement {
  const { item, shown, whatIf, row } = props;
  const typed = row === "demand" ? whatIf.demand : whatIf.supplyDelta;
  const commit = (week: number, text: string): boolean => {
    const cell = at(shown.cells, week);
    const value = parseQuantity(text, cell[row]);
    if (value === undefined) {
      return false;
    }
    const name = at(item.weeks, week);
    props.onWhatIf(
      row === "demand"
        ? typeDemand(whatIf, name, value)
        : typeSupply(whatIf, name, value, cell.supply),
    );
    props.onTyped(row, week);
    return true;
  };
  return (
    <tr>
      <td className="sticky rowlab">
        {props.name} <Pencil />
      </td>
      {shown.cells.map((cell, week) => {
        const live = at(item.baseline.cells, week)[row];
        const name = at(item.weeks, week);
        return (
          <EditableCell
            key={name}
            label={`${props.name}, week of ${dayLabel(name)}`}
            value={cell[row]}
            was={differs(cell[row], live) ? live : null}
            typed={typed[name] !== undefined}
            editing={props.editing?.row === row && props.editing.week === week}
            onStart={() => {
              props.onEdit({ row, week });
            }}
            onCommit={(text) => commit(week, text)}
            onCancel={() => {
              props.onEdit(null);
            }}
            onMove={(step) => {
              const next = week + step;
              props.onEdit(next >= 0 && next < shown.cells.length ? { row, week: next } : null);
            }}
          />
        );
      })}
    </tr>
  );
}

function NotCounted({ item, shown, whatIf, onWhatIf }: Props): ReactElement {
  return (
    <tr>
      <td className="sticky">Not counted</td>
      {shown.cells.map((cell, week) => (
        <td key={at(item.weeks, week)} className={cell.not_counted > 0 ? "edit pick" : "muted"}>
          {cell.not_counted > 0 ? (
            <button
              type="button"
              className="cell"
              title="Count this supply in your what-if"
              onClick={() => {
                onWhatIf(countWeek(whatIf, item, week));
              }}
            >
              {compact(cell.not_counted)}
              <span className="cta">Count it</span>
            </button>
          ) : (
            DASH
          )}
        </td>
      ))}
    </tr>
  );
}

function StockRows({ item, shown }: Pick<Props, "item" | "shown">): ReactElement {
  const active = item.what_if !== null;
  const cellClass = (cell: WeekCell): string =>
    `c${String(cell.status)}${cell.closing <= 0 ? " neg" : ""}`;
  return (
    <>
      <tr>
        <td className="sticky">Closing stock, projected</td>
        {shown.cells.map((cell, week) => {
          const live = at(item.baseline.cells, week).closing;
          return (
            <td key={at(item.weeks, week)} className={cellClass(cell)}>
              {compact(cell.closing)}
              {active && differs(cell.closing, live) && (
                <span className="wasv">{compact(live)}</span>
              )}
            </td>
          );
        })}
      </tr>
      <tr>
        <td className="sticky">Days on hand</td>
        {shown.cells.map((cell, week) => (
          <td key={at(item.weeks, week)} className={`c${String(cell.status)}`}>
            {wholeDays(cell.doh)}
          </td>
        ))}
      </tr>
    </>
  );
}

interface BarProps extends Props {
  /** The week whose typed demand can be carried forward, if any. */
  fill: number | null;
  onFill: (week: number) => void;
}

function EditBar(props: BarProps): ReactElement {
  const { item, whatIf, changes, fill } = props;
  if (changes === 0) {
    return (
      <div className="editbar">
        <span>
          <Pencil /> <b>You can type in this table.</b> Click a demand or supply figure and enter a
          new one, such as 30k or +10%. Stock and days on hand recalculate.
        </span>
      </div>
    );
  }
  return (
    <div className="editbar on">
      <span>
        <b>
          {changes} {changes === 1 ? "change" : "changes"} in your what-if.
        </b>{" "}
        Figures you typed are highlighted, live values are struck through.
      </span>
      <span className="spacer" />
      {fill !== null && (
        <button
          type="button"
          className="btn ghost small"
          onClick={() => {
            props.onFill(fill);
          }}
        >
          Use {compact(whatIf.demand[at(item.weeks, fill)] ?? 0)} in all later weeks
        </button>
      )}
      <button type="button" className="btn ghost small" onClick={props.onReview}>
        Review changes
      </button>
    </div>
  );
}

/** Every figure by week. Demand and supply can be typed over; the rest is calculated. */
export function FiguresTable(props: Props): ReactElement {
  const { item, shown, whatIf } = props;
  const [editing, setEditing] = useState<Editing | null>(null);
  const [lastDemand, setLastDemand] = useState<number | null>(null);
  const weeks = item.weeks.length;
  const canFill =
    lastDemand !== null &&
    lastDemand < weeks - 1 &&
    whatIf.demand[at(item.weeks, lastDemand)] !== undefined;
  const rowProps = {
    ...props,
    editing,
    onEdit: setEditing,
    onTyped: (row: Row, week: number): void => {
      setLastDemand(row === "demand" ? week : null);
    },
  };
  const hasPurchaseReqs = shown.cells.some((cell) => cell.purchase_reqs > 0);
  return (
    <>
      <EditBar
        {...props}
        fill={canFill ? lastDemand : null}
        onFill={(week) => {
          props.onWhatIf(fillDemand(whatIf, item.weeks, week));
          setLastDemand(null);
        }}
      />
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th className="sticky">Week of</th>
              {item.weeks.map((week) => (
                <th key={week}>{dayLabel(week)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <Group name="Demand" weeks={weeks} />
            <EditRow {...rowProps} row="demand" name="Demand used" />
            <Group name="Supply" weeks={weeks} />
            <EditRow {...rowProps} row="supply" name="Supply counted" />
            {hasPurchaseReqs && (
              <PlainRow
                name={
                  item.purchase_reqs_counted
                    ? "Purchase requisitions"
                    : "Purchase requisitions, left out"
                }
                cells={shown.cells.map((cell) => quantity(cell.purchase_reqs))}
              />
            )}
            <NotCounted {...props} />
            <Group name="Stock, calculated" weeks={weeks} />
            <StockRows item={item} shown={shown} />
            <PlainRow name="Minimum days" cells={shown.cells.map((c) => wholeDays(c.min_doh))} />
            <PlainRow name="Maximum days" cells={shown.cells.map((c) => wholeDays(c.max_doh))} />
          </tbody>
        </table>
      </div>
    </>
  );
}
