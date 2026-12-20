import { expect, spyOn, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { changedCompilerInputRead } from "../quality/compiler-input-test-helper";
import { observedUnitTool, typeScriptGraphFixture } from "./contract-compiler-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { repositorySnapshot } from "./harness-contract-cli";
import { executionGraph } from "./harness-contract-graph";

export function contractCompilerResolver(): void {
  test("external tool binding is separate from owned sources and retains both lane edges", () => {
    const snapshot = typeScriptGraphFixture();
    expect(checkHarnessContract(snapshot)).toEqual([]);
    expect(snapshot.graph.externalToolBindings?.map(({ lane, target }) => [lane, target])).toEqual([
      ["local", "node_modules/typescript/bin/tsc"],
      ["ci", "node_modules/typescript/bin/tsc"],
    ]);
    expect(snapshot.graph.local.has("node_modules/typescript/bin/tsc")).toBe(false);
    expect(snapshot.graph.ci.has("node_modules/typescript/bin/tsc")).toBe(false);
  });

  test("actual repository keeps the public compiler resolver fresh after graph inspection", () => {
    const root = path.resolve(import.meta.dir, "../..");
    const snapshot = repositorySnapshot(root, []);
    const request = snapshot.graph.externalToolBindings?.[0];
    if (!request) throw new Error("actual TypeScript bootstrap request missing");
    const resolve = snapshot.externalToolResolver;
    if (!resolve) throw new Error("actual TypeScript compiler resolver missing");
    expect(resolve(request)).toBeDefined();
    const read = changedCompilerInputRead(root, spyOn);
    try {
      expect(() => resolve(request)).toThrow(
        "TypeScript compiler input changed: node_modules/typescript/lib/tsc.js",
      );
    } finally {
      read.mockRestore();
    }
  });

  test("external tool reports a post-graph resolver failure as unavailable", () => {
    const snapshot = typeScriptGraphFixture();
    snapshot.externalToolResolver = () => {
      throw new Error("TypeScript compiler input changed: node_modules/typescript/lib/tsc.js");
    };
    expect(checkHarnessContract(snapshot)).toContain(
      "external tool binding unavailable: node_modules/typescript/bin/tsc",
    );
  });

  test("executionGraph keeps pure source analysis and resolver observations in both lanes", () => {
    const snapshot = typeScriptGraphFixture();
    const caller = "scripts/quality/owned-type-projects.ts";
    const prior = snapshot.read;
    let callerReads = 0;
    let resolverCalls = 0;
    const graph = executionGraph(
      snapshot.policy,
      (name) => {
        if (name === caller) callerReads += 1;
        return prior(name);
      },
      {},
      new Set(["zod", "@swc/core"]),
      [],
      undefined,
      (request) => {
        resolverCalls += 1;
        return observedUnitTool(request);
      },
    );
    expect(callerReads).toBe(2);
    expect(resolverCalls).toBe(2);
    expect(graph.externalToolBindings?.map(({ lane, target }) => [lane, target])).toEqual([
      ["local", "node_modules/typescript/bin/tsc"],
      ["ci", "node_modules/typescript/bin/tsc"],
    ]);
  });

  test("executionGraph does not reuse a parsed source after a changed invocation", () => {
    const caller = "scripts/quality/owned-type-projects.ts";
    const actual = fs.readFileSync(
      path.join(import.meta.dir, "../quality/owned-type-projects.ts"),
      "utf8",
    );
    const original = typeScriptGraphFixture(actual);
    const changedSource = actual.replace(
      "const authorities = typeAuthorities(root, name);",
      'execFileSync(process.execPath, ["unknown.ts"]); const authorities = typeAuthorities(root, name);',
    );
    expect(changedSource).not.toBe(actual);
    const changed = typeScriptGraphFixture(changedSource);
    expect(original.graph.externalToolBindings).not.toEqual([]);
    expect(changed.graph.externalToolBindings).toEqual([]);
    expect(checkHarnessContract(changed).length).toBeGreaterThan(0);
    expect(changed.graph.errors).not.toContain(`missing code: ${caller}`);
  });

  test("executionGraph walkers do not mutate the AST reused across lanes", () => {
    const bindings = typeScriptGraphFixture().graph.externalToolBindings ?? [];
    expect(bindings.map(({ lane }) => lane)).toEqual(["local", "ci"]);
    const withoutLane = bindings.map(({ lane: _lane, ...binding }) => binding);
    expect(withoutLane[0]).toEqual(withoutLane[1]);
    expect(withoutLane[0]).not.toBe(withoutLane[1]);
  });
}
