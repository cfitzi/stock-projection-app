import { useQuery } from "@tanstack/react-query";
import { type ReactElement, useRef, useState } from "react";

import type { ItemRef, ProjectionQuery, SearchQuery } from "@/client/types.gen";
import { Magnifier } from "@/components/icons";
import { useDebouncedValue } from "@/hooks/use-debounce";
import { useDismiss } from "@/hooks/use-dismiss";
import { itemKey } from "@/lib/item";
import { searchOptions } from "@/lib/projection-api";

interface Props {
  query: ProjectionQuery;
  onOpen: (item: ItemRef) => void;
}

const MIN_LETTERS = 2;
// Search once the planner pauses, not on every letter.
const TYPING_PAUSE_MS = 250;

/** Finds a country or material anywhere in the planner's data and opens it. */
export function Search({ query, onOpen }: Props): ReactElement {
  const [text, setText] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  const wanted = text.trim().length >= MIN_LETTERS;
  const settled = useDebouncedValue(text.trim(), TYPING_PAUSE_MS);
  // Search looks through everything the planner can see, so the scope's
  // filters are left out: changing them asks nothing new.
  const weeks = query.scope?.weeks;
  const body: SearchQuery = {
    ...query,
    scope: weeks === undefined ? {} : { weeks },
    text: settled,
  };
  const found = useQuery({
    ...searchOptions(body),
    enabled: wanted && settled.length >= MIN_LETTERS,
  });
  useDismiss(ref, wanted, () => {
    setText("");
  });
  return (
    <div className="search" role="search" ref={ref}>
      <Magnifier />
      <input
        type="search"
        aria-label="Find a country or material"
        placeholder="Find a country or material"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
        }}
      />
      {wanted && found.data && (
        <ul className="menu-list" aria-label="Search results">
          {found.data.length === 0 && <li className="caption">Nothing found.</li>}
          {found.data.map((item) => (
            <li key={itemKey(item)}>
              <button
                type="button"
                onClick={() => {
                  onOpen(item);
                  setText("");
                }}
              >
                {item.country} · {item.material_text}
                <small>Material {item.material_id}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
