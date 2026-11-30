import { fireEvent, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { ExportButton } from "@/components/export-button";
import { bodies, stubApi } from "@/testing/api";
import { renderWithApi } from "@/testing/render";

it("asks the API for a workbook and hands it to the browser as a download", async () => {
  const calls = stubApi();
  const createObjectURL = vi.fn(() => "blob:workbook");
  const revokeObjectURL = vi.fn();
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL }));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  renderWithApi(<ExportButton body={{ scope: { weeks: 13 } }} label="Export to Excel" />);

  fireEvent.click(screen.getByRole("button", { name: "Export to Excel" }));

  await waitFor(() => {
    expect(click).toHaveBeenCalledOnce();
  });
  expect(bodies(calls, "projection/export")).toEqual([{ scope: { weeks: 13 } }]);
  expect(createObjectURL).toHaveBeenCalledWith(expect.any(Blob));
  expect(revokeObjectURL).toHaveBeenCalledWith("blob:workbook");
});

it("can be switched off", () => {
  renderWithApi(<ExportButton body={{}} label="Export what-if" disabled />);

  expect(screen.getByRole("button", { name: "Export what-if" })).toBeDisabled();
});
