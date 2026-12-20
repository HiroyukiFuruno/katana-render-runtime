import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { entrypointOwnerPaths } from "./runtime-unused-entrypoint-owner";

import { actualGeneratedFixture } from "./runtime-unused-semantic-adapter_test_actual";

const constructorFields = [
  "name",
  "outputFile",
  "fragments",
  "entrypoint",
  "bundledEntryPath",
] as const;
const constructorCases: { name: string; change: (code: string) => string }[] =
  constructorFields.flatMap((field) => [
    {
      name: `rename ${field}`,
      change: (code: string) => code.replace(`readonly ${field}:`, `readonly ignored_${field}:`),
    },
    {
      name: `missing property ${field}`,
      change: (code: string) => code.replace(`readonly ${field}:`, `${field}:`),
    },
  ]);
for (let index = 0; index < constructorFields.length - 1; index++) {
  const left = constructorFields[index],
    right = constructorFields[index + 1];
  constructorCases.push({
    name: `order ${left}/${right}`,
    change: (code: string) => {
      const lines = code.split("\n");
      const from = lines.findIndex((line) => line.includes(`readonly ${left}:`));
      const to = lines.findIndex((line) => line.includes(`readonly ${right}:`));
      const first = lines[from],
        second = lines[to];
      if (!first || !second) throw new Error("missing constructor order fixture");
      lines[from] = second;
      lines[to] = first;
      return lines.join("\n");
    },
  });
}
constructorCases.push(
  {
    name: "missing classic default",
    change: (code) =>
      code.replace(
        "readonly bundledEntryPath: string | null = null",
        "readonly bundledEntryPath: string | null",
      ),
  },
  {
    name: "extra constructor mutation",
    change: (code) => code.replace(") {}", ') { this.entrypoint = ""; }'),
  },
  {
    name: "entrypoint wrong type",
    change: (code) => code.replace("readonly entrypoint: string", "readonly entrypoint: number"),
  },
);
for (const countercase of constructorCases)
  test(`finite constructor mapping rejects ${countercase.name} with current physical owner SHA`, () => {
    const item = actualGeneratedFixture(),
      selectedRoot = item.physicalOwnerFixture();
    const file = path.join(selectedRoot, entrypointOwnerPaths[2]);
    const original = fs.readFileSync(file, "utf8");
    const changed = countercase.change(original);
    expect(changed).not.toBe(original);
    fs.writeFileSync(file, changed);
    item.refreshOwnerPins(selectedRoot);
    expect(() => item.run(undefined, selectedRoot)).toThrow();
  });
