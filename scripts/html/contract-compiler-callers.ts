import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { observedUnitTool, typeScriptGraphFixture } from "./contract-compiler-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractCompilerCallers(): void {
  test.each([
    [
      "other bootstrap",
      "../../node_modules/typescript/bin/tsc",
      "../../node_modules/other/bin/tsc",
    ],
    ["different method", "execFileSync(", "spawnSync("],
    ["unsafe configuration", "const config = safeFile(root, name);", "const config = name;"],
    ["preload tail", '"--showConfig",', '"--require", "unknown-preload", "--showConfig",'],
    ["spread array", '"--showConfig",', '...flags, "--showConfig",'],
    ["weak path check", "fs.lstatSync(current).isSymbolicLink()", "false"],
    [
      "overridden path check",
      "export function safeFile(",
      "export function safeFile(root: string, name: string) { return name; } export function safeFile(",
    ],
    [
      "new launch",
      "const authorities = typeAuthorities(root, name);",
      'execFileSync(process.execPath, ["unknown.ts"]); const authorities = typeAuthorities(root, name);',
    ],
    [
      "compiler runtime pin drift",
      'process.versions.bun !== "1.4.5"',
      'process.versions.bun !== "1.4.6"',
    ],
  ])("external tool rejects changed actual route %s", (_name, before, after) => {
    const owner =
      _name === "compiler runtime pin drift"
        ? "owned-compiler-input"
        : _name.endsWith("path check")
          ? "owned-compiler-path"
          : "owned-type-projects";
    const actual = fs.readFileSync(path.join(import.meta.dir, `../quality/${owner}.ts`), "utf8");
    expect(actual).toContain(before);
    const snapshot = typeScriptGraphFixture(actual.replace(before, after), owner);
    expect(snapshot.graph.externalToolBindings).toEqual([]);
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test.each([
    "missing resolver",
    "undefined record",
    "changed pins",
    "changed runtime version",
    "changed caller",
    "untracked caller",
  ])("external tool rejects post-graph %s", (kind) => {
    const snapshot = typeScriptGraphFixture();
    if (kind === "missing resolver") delete snapshot.externalToolResolver;
    else if (kind === "undefined record") snapshot.externalToolResolver = () => undefined;
    else if (kind === "changed pins")
      snapshot.externalToolResolver = (request) => ({
        ...observedUnitTool(request),
        runtime: { kind: "bun", version: "1.4.5", path: "/different/bun", sha256: "2".repeat(64) },
      });
    else if (kind === "changed runtime version")
      snapshot.externalToolResolver = (request) => {
        const binding = observedUnitTool(request);
        Reflect.set(binding.runtime, "version", "1.4.4");
        return binding;
      };
    else if (kind === "changed caller") {
      const prior = snapshot.read;
      snapshot.read = (name) =>
        name === "scripts/quality/owned-type-projects.ts"
          ? `${prior(name)}\n// changed bytes\n`
          : prior(name);
    } else snapshot.tracked.delete("scripts/quality/owned-type-projects.ts");
    expect(checkHarnessContract(snapshot).length).toBeGreaterThan(0);
  });

  test("keeps an unverified TypeScript executable external while rejecting the failed binding", () => {
    const snapshot = typeScriptGraphFixture();
    snapshot.externalToolResolver = (request) => {
      const binding = observedUnitTool(request);
      Reflect.set(binding.runtime, "version", "1.4.4");
      return binding;
    };
    expect(snapshot.graph.local.has("node_modules/typescript/bin/tsc")).toBe(false);
    expect(snapshot.graph.ci.has("node_modules/typescript/bin/tsc")).toBe(false);
    expect(checkHarnessContract(snapshot)).toEqual(
      expect.arrayContaining([
        "external tool binding changed/unverified: node_modules/typescript/bin/tsc",
      ]),
    );
  });
}
