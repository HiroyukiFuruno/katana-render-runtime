import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { validationCycles } from "./validation-module-edges";

export function validationLayerDependencies(): void {
  test("validation modules detect an import cycle through a re-export", () => {
    const source: Record<string, string> = {
      "entry.ts": 'import "./reader";',
      "reader.ts": 'export { rule } from "./rules";',
      "rules.ts": 'import "./entry";',
    };
    expect(validationCycles(["entry.ts"], (name) => source[name])).toEqual([
      ["entry.ts", "reader.ts", "rules.ts", "entry.ts"],
    ]);
    source["rules.ts"] =
      'import type {Source} from "./entry"; import {type Contract} from "./reader";';
    expect(validationCycles(["entry.ts"], (name) => source[name])).toEqual([]);
  });
  test("validation modules keep the two verification layers and their test suites acyclic", () => {
    const root = path.resolve(import.meta.dir, "../..");
    const entries = [
      "scripts/html/harness-contract-graph.ts",
      "scripts/html/harness-contract_test.ts",
      "scripts/quality/owned-validation-contract.ts",
      "scripts/quality/owned-validation-contract_test.ts",
    ];
    const cycles = validationCycles(entries, (name) => {
      if (!name.startsWith("scripts/") && !name.startsWith("crates/"))
        throw new Error(`unexpected validation import ${name}`);
      return fs.readFileSync(path.join(root, name), "utf8");
    });
    const usesValidation = (name: string) =>
      name.startsWith("scripts/quality/") || name.startsWith("scripts/html/");
    expect(cycles.filter((cycle) => cycle.some(usesValidation))).toEqual([]);
  });
}
