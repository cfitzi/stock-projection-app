import { type KeyboardEvent, type ReactElement, useRef, useState } from "react";

import { compact, quantity } from "@/lib/format";

interface Props {
  /** What the cell is, for assistive technology: "Demand, week of 4 Jan". */
  label: string;
  value: number;
  /** The live value, when the what-if shows another one. */
  was: number | null;
  /** Whether the planner typed this figure. */
  typed: boolean;
  editing: boolean;
  onStart: () => void;
  /** Takes the typed text; returns false when it is no quantity. */
  onCommit: (text: string) => boolean;
  onCancel: () => void;
  /** Tab or Shift+Tab: go on to the next or previous week. */
  onMove: (step: 1 | -1) => void;
}

function Editor(props: Props & { initial: string }): ReactElement {
  const [text, setText] = useState(props.initial);
  const [bad, setBad] = useState(false);
  // Enter and Tab close the editor themselves; the blur that follows must not commit again.
  const closed = useRef(false);
  const close = (): void => {
    closed.current = true;
    props.onCancel();
  };
  /** Hands over what was typed. Untouched text is no change; text that is no quantity is refused. */
  const commit = (): boolean => {
    if (text.trim() === props.initial) {
      return true;
    }
    const accepted = props.onCommit(text);
    setBad(!accepted);
    return accepted;
  };
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === "Enter") {
      // Text that is no quantity keeps the cell open, so it can be corrected.
      if (commit()) {
        close();
      }
    } else if (event.key === "Tab") {
      event.preventDefault();
      commit();
      closed.current = true;
      props.onMove(event.shiftKey ? -1 : 1);
    } else if (event.key === "Escape") {
      close();
    }
  };
  return (
    <td className="edit editing">
      <input
        className={bad ? "cellin bad" : "cellin"}
        aria-label={props.label}
        aria-invalid={bad}
        autoFocus
        autoComplete="off"
        placeholder="0"
        value={text}
        onFocus={(event) => {
          event.target.select();
        }}
        onChange={(event) => {
          setText(event.target.value);
          setBad(false);
        }}
        onKeyDown={onKeyDown}
        onBlur={() => {
          if (!closed.current) {
            commit();
            props.onCancel();
          }
        }}
      />
    </td>
  );
}

/** A figure the planner can type over: click it, type, Enter. */
export function EditableCell(props: Props): ReactElement {
  if (props.editing) {
    const initial = props.value === 0 && !props.typed ? "" : compact(props.value);
    return <Editor {...props} initial={initial} />;
  }
  return (
    <td className={props.typed ? "edit ed" : "edit"}>
      <button type="button" className="cell" aria-label={props.label} onClick={props.onStart}>
        {quantity(props.value)}
        {props.was !== null && <span className="wasv">{compact(props.was)}</span>}
      </button>
    </td>
  );
}
