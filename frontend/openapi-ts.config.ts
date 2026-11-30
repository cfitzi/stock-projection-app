import { defineConfig } from "@hey-api/openapi-ts";

// The schema is exported from the FastAPI code by scripts/generate-client.sh.
// src/client is generated output: never edit it by hand, regenerate instead.
//
// scripts/generate-client.sh --diff sets the two variables to generate into a
// scratch directory and compare, without touching the committed files.
export default defineConfig({
  input: process.env["OPENAPI_TS_INPUT"] ?? "./openapi.json",
  output: {
    path: process.env["OPENAPI_TS_OUTPUT"] ?? "src/client",
    // The generator calls this without a file for the HTTP runtime it copies
    // in verbatim (src/client/client, src/client/core). That vendored code
    // does not compile under exactOptionalPropertyTypes, and TypeScript has
    // no per-folder flags, so its errors are silenced at the source. Files
    // generated from our schema keep full type checking.
    header: ({ defaultValue, file }) =>
      file === undefined ? [...defaultValue, "// @ts-nocheck"] : [...defaultValue],
  },
  plugins: ["@hey-api/client-fetch", "@tanstack/react-query"],
});
