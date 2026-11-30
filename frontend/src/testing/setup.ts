import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import { client } from "@/client/client.gen";

// The app calls the API with relative URLs, which a browser resolves against
// the page. Node's Request has no page to resolve against and rejects them.
client.setConfig({ baseUrl: window.location.origin });

afterEach(cleanup);

// jsdom has no layout, so scrolling to the top of a new screen has nothing to
// do. Stubbed before every test, because stubbed globals are reset after each.
beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
});

afterEach(() => {
  window.localStorage.clear();
});
