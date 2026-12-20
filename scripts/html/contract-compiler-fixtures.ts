import fs from "node:fs";
import path from "node:path";
import { fixture } from "./contract-base-fixtures";
import type { HarnessSnapshot } from "./harness-contract";
import {
  type ExternalToolBinding,
  type ExternalToolRequest,
  executionGraph,
} from "./harness-contract-graph";

export function observedUnitTool(request: ExternalToolRequest): ExternalToolBinding {
  return {
    ...request,
    packageName: "typescript",
    packageVersion: "7.1.2",
    verification: "observed-local-pins",
    artifactVerified: false,
    inputPins: [{ name: "unit-observation", physicalPath: "/unit/tool", sha256: "0".repeat(64) }],
    runtime: { kind: "bun", version: "1.4.5", path: "/unit/bun", sha256: "1".repeat(64) },
    lockIdentities: [
      { name: "typescript", version: "7.1.2", defaultRegistry: true, integrity: "sha512-unit" },
    ],
  };
}

export function typeScriptGraphFixture(
  source?: string,
  target = "owned-type-projects",
): HarnessSnapshot {
  const snapshot = fixture();
  const caller = `scripts/quality/${target}.ts`;
  const actual = fs.readFileSync(
    path.join(import.meta.dir, "../quality/owned-type-projects.ts"),
    "utf8",
  );
  const files = new Map([
    ["scripts/quality/owned-type-projects.ts", actual],
    ["scripts/html/harness-contract-graph.ts", "export const graph = true;"],
    ["scripts/quality/mathjax-declaration-contract.ts", "export const contract = true;"],
  ]);
  for (const part of ["input", "path", "configuration", "resolver"]) {
    const name = `scripts/quality/owned-compiler-${part}.ts`;
    files.set(name, fs.readFileSync(path.join(import.meta.dir, "../..", name), "utf8"));
  }
  if (source !== undefined) files.set(caller, source);
  const prior = snapshot.read;
  snapshot.read = (name) =>
    files.get(name) ??
    (name === "scripts/html/main.ts"
      ? `import "../quality/owned-type-projects"; import "./helper";`
      : prior(name));
  snapshot.codeFiles.push(...files.keys());
  for (const file of files.keys()) snapshot.tracked.add(file);
  snapshot.externalToolResolver = observedUnitTool;
  snapshot.graph = executionGraph(
    snapshot.policy,
    snapshot.read,
    {},
    new Set(["zod", "@swc/core"]),
    [],
    undefined,
    snapshot.externalToolResolver,
  );
  return snapshot;
}
