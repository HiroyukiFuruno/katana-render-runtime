import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { parseSync } from "@swc/core";
import { z } from "zod";
import { observedUnitTool, typeScriptGraphFixture } from "./contract-compiler-fixtures";
import { checkHarnessContract } from "./harness-contract";
import {
  type ExternalToolBinding,
  type ExternalToolResolver,
  executionGraph,
  sourceCode,
} from "./harness-contract-graph";

function incompatibleResolver(kind: string): ExternalToolResolver {
  return (request) => {
    if (kind === "undefined") return undefined;
    if (kind === "exception") throw new Error("binding unavailable");
    const binding = observedUnitTool(request);
    if (kind === "wrong caller") binding.caller = "scripts/html/other.ts";
    if (kind === "wrong target") binding.target = "node_modules/other/bin/tsc";
    if (kind === "empty pins") binding.inputPins = [];
    if (kind === "official claim") Reflect.set(binding, "artifactVerified", true);
    return binding;
  };
}

function findCompilerCalls(module: unknown) {
  const calls: Array<{ span: { start: number; end: number } }> = [];
  const visit = (value: unknown): void => {
    if (Array.isArray(value)) {
      for (const child of value) visit(child);
      return;
    }
    const node = z.record(z.string(), z.unknown()).safeParse(value);
    if (!node.success) return;
    const call = z
      .object({
        type: z.literal("CallExpression"),
        callee: z.object({ type: z.literal("Identifier"), value: z.literal("spawnSync") }),
        arguments: z.array(z.object({ expression: z.unknown() })),
        span: z.object({ start: z.number(), end: z.number() }),
      })
      .safeParse(node.data);
    if (call.success) calls.push(call.data);
    for (const child of Object.values(node.data)) visit(child);
  };
  visit(module);
  return calls;
}

export function contractCompilerQuery(): void {
  test.each([
    "undefined",
    "exception",
    "wrong caller",
    "wrong target",
    "empty pins",
    "official claim",
  ])("external tool rejects supplied record %s", (kind) => {
    const snapshot = typeScriptGraphFixture();
    snapshot.externalToolResolver = incompatibleResolver(kind);
    snapshot.graph = executionGraph(
      snapshot.policy,
      snapshot.read,
      {},
      new Set(["zod", "@swc/core"]),
      [],
      undefined,
      snapshot.externalToolResolver,
    );
    expect(snapshot.graph.externalToolBindings).toEqual([]);
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test("external tool canonical query under another caller remains unresolved owned execution", () => {
    const source = fs.readFileSync(
      path.join(import.meta.dir, "../quality/owned-type-projects.ts"),
      "utf8",
    );
    const captured: ExternalToolBinding[] = [];
    const references = sourceCode(source, {
      name: "scripts/html/copied-query.ts",
      read: () => undefined,
      resolveExternalTool: observedUnitTool,
      onExternalToolBinding: (binding) => captured.push(binding),
    });
    expect(captured).toEqual([]);
    expect(references).toContain("!execute-local:../../node_modules/typescript/bin/tsc");
  });

  test.each(["bundle-utility-types_test.ts", "bundle-compiler-fixture.ts"])(
    "actual TypeScript calls use the pinned compiler without a wrapper in %s",
    (name) => {
      const caller = path.join(import.meta.dir, "../runtime-bundles", name);
      const source = fs.readFileSync(caller, "utf8");
      const module = parseSync(source, { syntax: "typescript" });
      const calls = findCompilerCalls(module);
      expect(calls.length).toBe(1);
      for (const call of calls) {
        const actualCall = Buffer.from(source)
          .subarray(call.span.start - module.span.start, call.span.end - module.span.start)
          .toString();
        expect(actualCall).toMatch(/^spawnSync\(\s*"bunx",\s*\["--no-install",\s*"tsc",/);
        const references = sourceCode(
          `import { spawnSync } from "node:child_process"; ${actualCall};`,
        );
        expect(references).not.toContain("!unresolved-executable");
      }
      expect(sourceCode(source)).not.toContain("!unresolved-executable");
    },
  );
}
