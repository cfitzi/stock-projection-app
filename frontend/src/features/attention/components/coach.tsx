import type { ReactElement } from "react";

const STEPS = [
  ["See what needs attention", "Items are sorted by how soon they go wrong."],
  ["Open an item to see why", "One chart shows stock against its policy range."],
  ["Try a what-if", "Nothing you change touches live data or other users."],
] as const;

/** Three steps for a first visit. It replaces a separate "How to use" page. */
export function Coach({ onDismiss }: { onDismiss: () => void }): ReactElement {
  return (
    <div className="coach">
      <h3>New here? It takes three steps</h3>
      <ol>
        {STEPS.map(([title, text], index) => (
          <li key={title}>
            <i>{index + 1}</i>
            <div>
              <b>{title}</b>
              <span>{text}</span>
            </div>
          </li>
        ))}
      </ol>
      <button type="button" onClick={onDismiss}>
        Got it
      </button>
    </div>
  );
}
