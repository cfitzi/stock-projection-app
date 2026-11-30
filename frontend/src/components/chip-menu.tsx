import { type ReactElement, useRef, useState } from "react";

import { ChevronDown } from "@/components/icons";
import { useDismiss } from "@/hooks/use-dismiss";

interface Props<T> {
  /** What the menu chooses, for assistive technology: "Brand". */
  label: string;
  /** The text on the chip: the current choice. */
  text: string;
  options: readonly { value: T; label: string }[];
  onSelect: (value: T) => void;
  quiet?: boolean;
}

/** A pill that opens a short list of choices. */
export function ChipMenu<T>({
  label,
  text,
  options,
  onSelect,
  quiet = false,
}: Props<T>): ReactElement {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useDismiss(ref, open, () => {
    setOpen(false);
  });
  return (
    <span className="menu" ref={ref}>
      <button
        type="button"
        className={quiet ? "chip quiet" : "chip"}
        aria-label={`${label}: ${text}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
        }}
      >
        {text} <ChevronDown />
      </button>
      {open && (
        <ul className="menu-list" role="listbox" aria-label={label}>
          {options.map((option) => (
            <li key={option.label} role="option" aria-selected={option.label === text}>
              <button
                type="button"
                onClick={() => {
                  onSelect(option.value);
                  setOpen(false);
                }}
              >
                {option.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </span>
  );
}
