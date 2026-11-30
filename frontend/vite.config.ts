import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Coverage thresholds are gates, not aspirations. Changes require an ADR.
const COVERAGE_THRESHOLD_PERCENT = 85;

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  server: {
    // Same origin in development as in production: the browser only ever
    // talks to one host, so the API needs no CORS configuration.
    proxy: { "/api": "http://localhost:8000" },
  },
  // build.assetsDir stays at its default "assets": the backend gives that
  // prefix immutable cache headers (backend/src/app/spa.py).
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/testing/setup.ts"],
    unstubGlobals: true,
    coverage: {
      provider: "v8",
      include: ["src/**"],
      exclude: [
        "src/client/**", // generated from the OpenAPI schema
        "src/testing/**",
        "src/main.tsx", // DOM bootstrap only; covered by the image smoke test
        "src/**/*.test.{ts,tsx}",
      ],
      thresholds: {
        lines: COVERAGE_THRESHOLD_PERCENT,
        branches: COVERAGE_THRESHOLD_PERCENT,
        functions: COVERAGE_THRESHOLD_PERCENT,
        statements: COVERAGE_THRESHOLD_PERCENT,
      },
    },
  },
});
