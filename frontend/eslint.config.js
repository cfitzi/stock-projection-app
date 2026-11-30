// Strict, type-aware lint gates. Rules change only via an ADR.
import prettierConfig from "eslint-config-prettier";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  // src/client is generated from the OpenAPI schema; its quality gate is the
  // generator plus the type checker, not a style review.
  { ignores: ["dist/**", "coverage/**", "node_modules/**", "src/client/**"] },

  ...tseslint.configs.strictTypeChecked,
  ...tseslint.configs.stylisticTypeChecked,
  reactHooks.configs.flat["recommended-latest"],

  {
    // Inline comments that switch a rule off have no effect and are reported,
    // so a rule can only be changed here, where an ADR is required (ADR-0002).
    linterOptions: { noInlineConfig: true },
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      // Structure: mirrors the Python gates (mccabe 10, nesting 3)
      complexity: ["error", 10],
      "max-depth": ["error", 3],
      "max-params": ["error", 5],

      // Contract clarity at module boundaries
      "@typescript-eslint/explicit-module-boundary-types": "error",
      "@typescript-eslint/switch-exhaustiveness-check": "error",

      // Async correctness (explicit even where strict presets cover it)
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "no-await-in-loop": "warn", // sometimes right: justify in a comment

      // Fail loud, log properly
      "no-console": ["error", { allow: ["warn", "error"] }],
      "@typescript-eslint/only-throw-error": "error",
    },
  },

  {
    // The API contract (ADR-0001): hand-written code reaches the backend only
    // through the generated client, so a backend change is a compile error.
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["**/*.test.{ts,tsx}", "src/testing/**"],
    rules: {
      "no-restricted-globals": [
        "error",
        {
          name: "fetch",
          message:
            "Call the API through the generated client (@/client/@tanstack/react-query.gen), not fetch. See docs/adr/0001-initial-architecture.md, 'API contract'.",
        },
        {
          name: "XMLHttpRequest",
          message:
            "Call the API through the generated client (@/client/@tanstack/react-query.gen). See docs/adr/0001-initial-architecture.md, 'API contract'.",
        },
      ],
    },
  },

  {
    files: ["**/*.test.{ts,tsx}", "src/testing/**"],
    rules: {
      "@typescript-eslint/no-non-null-assertion": "off", // fine in assertions
      "max-params": "off",
    },
  },

  // Plain JS config files belong to no tsconfig, so type-aware rules cannot run.
  { files: ["**/*.{js,cjs}"], ...tseslint.configs.disableTypeChecked },

  // Must be last: disables rules that fight Prettier
  prettierConfig,
);
