import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { App } from "@/app/app";

function respond(request: Request): Response {
  if (new URL(request.url).pathname === "/api/v1/quotes") {
    return Response.json([{ id: 1, text: "First.", author: "Ada" }]);
  }
  return Response.json({ status: "ok", version: "9.9.9" });
}

it("renders the shell and the features composed into it", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => Promise.resolve(respond(request))),
  );

  render(<App />);

  expect(screen.getByRole("heading", { level: 1, name: "App" })).toBeInTheDocument();
  expect(await screen.findByText("API is up, version 9.9.9.")).toBeInTheDocument();
  expect(await screen.findByText("First.")).toBeInTheDocument();
});
