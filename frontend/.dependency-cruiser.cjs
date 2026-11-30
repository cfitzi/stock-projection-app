// Architecture as a failing test, not a convention.
// Dependency direction is shared -> features -> app (docs/adr/0001).
module.exports = {
  forbidden: [
    {
      name: "no-circular",
      severity: "error",
      comment: "Circular dependencies make change risk non-local.",
      from: {},
      to: { circular: true },
    },
    {
      // Everything that is not the app shell, a feature or test setup counts
      // as shared, whatever the folder is called (ADR-0002).
      name: "shared-imports-nothing-above",
      severity: "error",
      comment:
        "ADR-0001: shared code must not know about features or the app shell. " +
        "Fix: move the import's target down into shared code, or compose in src/app.",
      from: { path: "^src/", pathNot: "^src/(app|features|testing)/|^src/main\\.tsx$" },
      to: { path: "^src/(features|app)/" },
    },
    {
      name: "no-barrel-files",
      severity: "error",
      comment:
        "ADR-0001: imports name the file; index.ts barrels hide cycles and defeat " +
        "tree-shaking. Fix: import the module that defines the symbol.",
      from: { path: "^src/", pathNot: "^src/client/" },
      to: { path: "(^|/)index\\.tsx?$", pathNot: "^src/client/|node_modules" },
    },
    {
      name: "features-do-not-import-app",
      severity: "error",
      comment: "ADR-0001: the app shell composes features, never the reverse.",
      from: { path: "^src/features/" },
      to: { path: "^src/app/" },
    },
    {
      name: "features-are-independent",
      severity: "error",
      comment:
        "ADR-0001: features never import each other. Fix: move what both need into " +
        "shared code (src/components, src/hooks, src/lib), or compose them in src/app.",
      from: { path: "^src/features/([^/]+)/" },
      to: { path: "^src/features/", pathNot: "^src/features/$1/" },
    },
    {
      name: "test-helpers-stay-in-tests",
      severity: "error",
      comment: "src/testing must never reach the production bundle.",
      from: { pathNot: ["\\.test\\.tsx?$", "^src/testing/"] },
      to: { path: "^src/testing/" },
    },
    {
      name: "no-orphans",
      severity: "warn",
      comment: "Dead modules rot; delete or wire them in.",
      from: { orphan: true, pathNot: ["\\.d\\.ts$", "^src/client/"] },
      to: {},
    },
  ],
  options: {
    doNotFollow: { path: ["node_modules", "^src/client/"] },
    tsConfig: { fileName: "tsconfig.app.json" },
  },
};
