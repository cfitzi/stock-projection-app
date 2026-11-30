import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { App } from "@/app/app";

it("renders the shell and the features composed into it", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(Response.json({ status: "ok", version: "9.9.9" }))),
  );

  render(<App />);

  expect(screen.getByRole("heading", { level: 1, name: "App" })).toBeInTheDocument();
  expect(await screen.findByText("API is up, version 9.9.9.")).toBeInTheDocument();
});
