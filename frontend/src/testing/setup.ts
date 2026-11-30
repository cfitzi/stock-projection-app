import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

import { client } from "@/client/client.gen";

// The app calls the API with relative URLs, which a browser resolves against
// the page. Node's Request has no page to resolve against and rejects them.
client.setConfig({ baseUrl: window.location.origin });

afterEach(cleanup);
