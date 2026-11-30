import { useMutation } from "@tanstack/react-query";
import type { ReactElement } from "react";

import { exportProjectionMutation } from "@/client/@tanstack/react-query.gen";
import type { ExportQuery } from "@/client/types.gen";
import { saveFile } from "@/lib/download";

interface Props {
  /** What to export: a scope, or one item with its what-if. */
  body: ExportQuery;
  label: string;
  className?: string;
  disabled?: boolean;
}

/** Asks the API for an Excel workbook and hands it to the browser. */
export function ExportButton({
  body,
  label,
  className = "btn ghost",
  disabled = false,
}: Props): ReactElement {
  const download = useMutation({
    ...exportProjectionMutation(),
    onSuccess: (file) => {
      saveFile(file, "stock-projection.xlsx");
    },
  });
  return (
    <button
      type="button"
      className={className}
      disabled={disabled || download.isPending}
      onClick={() => {
        download.mutate({ body });
      }}
    >
      {download.isPending ? "Preparing…" : label}
    </button>
  );
}
