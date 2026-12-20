import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import type { HarnessSnapshot } from "./harness-contract";
import { type ContractPolicy, executionGraph } from "./harness-contract-graph";

export function withModulePackage(action: (root: string, directory: string) => void): void {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "managed-module-resolution-"));
  const root = fs.realpathSync(directory);
  fs.mkdirSync(path.join(root, "scripts/html"), { recursive: true });
  fs.mkdirSync(path.join(root, "data"));
  fs.writeFileSync(path.join(root, "scripts/html/helper.ts"), "export const helper = true;");
  fs.writeFileSync(path.join(root, "data/helper.ts"), "export const data = true;");
  fs.writeFileSync(
    path.join(root, "package.json"),
    JSON.stringify({
      imports: { "#owned/helper": "./scripts/html/helper.ts", "#unmanaged": "./data/helper.ts" },
    }),
  );
  try {
    action(root, directory);
  } finally {
    fs.rmSync(directory, { recursive: true, force: true });
  }
}

export function fixture(): HarnessSnapshot {
  const policy: ContractPolicy = {
    schema: 1,
    codeRoots: ["scripts/"],
    localRecipes: ["check-assets"],
    localBridge: { recipe: "check", source: "scripts/hooks/run_parallel_checks.py" },
    ciWorkflow: ".github/workflows/test.yml",
    recipeDispatch: {},
  };
  const files = new Map([
    [
      "Justfile",
      "check:\n    python3 scripts/hooks/run_parallel_checks.py\ncheck-assets:\n    just html-test\nhtml-test:\n    bun scripts/html/main.ts --output tmp/report.json\n",
    ],
    ["scripts/hooks/run_parallel_checks.py", 'Lane("assets", "check-assets")'],
    [".github/workflows/test.yml", "run: just html-test"],
    [
      "scripts/html/main.ts",
      'import { helper } from "./helper"; helper("tmp/generated-output.ts");',
    ],
    ["scripts/html/helper.ts", "export function helper(output: string) { return output; }"],
  ]);
  const read = (name: string) => files.get(name);
  return {
    root: "/workspace",
    policy,
    read,
    graph: executionGraph(policy, read, {}, new Set()),
    codeFiles: ["scripts/html/main.ts", "scripts/html/helper.ts"],
    declaredCode: [],
    tracked: new Set(["scripts/html/main.ts", "scripts/html/helper.ts"]),
    biomeIncludes: ["scripts/**/*.ts", "!tmp"],
    typeIncludes: ["scripts/**/*.ts"],
    typeExcludes: ["tmp/**"],
  };
}

export function replaceSources(snapshot: HarnessSnapshot, changes: Record<string, string>): void {
  const prior = snapshot.read;
  snapshot.read = (name) => changes[name] ?? prior(name);
  const coverageContext = coverageFixtureContexts.get(snapshot);
  snapshot.graph = executionGraph(
    snapshot.policy,
    snapshot.read,
    {},
    coverageContext?.dependencies ?? new Set(),
    snapshot.codeFiles,
    coverageContext?.resolveCode,
  );
}

export const coverageFixtureContexts = new WeakMap<
  HarnessSnapshot,
  { dependencies: Set<string>; resolveCode: (reference: string, importer?: string) => string }
>();
