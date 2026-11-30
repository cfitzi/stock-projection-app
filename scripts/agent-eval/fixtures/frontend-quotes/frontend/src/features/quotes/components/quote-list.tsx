import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";

import { listQuotesOptions } from "@/client/@tanstack/react-query.gen";

/** Lists the quotes the API serves. */
export function QuoteList(): ReactElement {
  const quotes = useQuery(listQuotesOptions());

  if (quotes.isPending) {
    return <p role="status">Loading quotes…</p>;
  }
  if (quotes.isError) {
    return <p role="alert">The quotes could not be loaded.</p>;
  }
  return (
    <ul aria-label="Quotes">
      {quotes.data.map((quote) => (
        <li key={quote.id}>
          <blockquote>{quote.text}</blockquote>
          <cite>{quote.author}</cite>
        </li>
      ))}
    </ul>
  );
}
