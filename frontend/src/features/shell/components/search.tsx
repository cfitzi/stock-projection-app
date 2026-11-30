import { useQuery } from "@tanstack/react-query";
import { type ReactElement, useRef, useState } from "react";

import type { ItemRef, ProjectionQuery } from "@/client/types.gen";
import { Magnifier } from "@/components/icons";
import { useDismiss } from "@/hooks/use-dismiss";
import { searchOptions } from "@/lib/projection-api";

interface Props {
  query: ProjectionQuery;
  onOpen: (item: ItemRef) => void;
}

const MIN_LETTERS = 2;

/** Finds a country or material anywhere in the planner's data and opens it. */
export function Search({ query, onOpen }: Props): ReactElement {
  const [text, setText] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  const wanted = text.trim().length >= MIN_LETTERS;
  const found = useQuery({ ...searchOptions({ ...query, text: text.trim() }), enabled: wanted });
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
            <li key={`${item.country_id}|${item.material_id}`}>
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
