import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { executionGraph, sourceCode } from "./harness-contract-graph";

export function contractProcessApi(): void {
  test.each([
    [
      "const alias",
      'import { spawnSync } from "node:child_process"; const launch = spawnSync; launch("node", ["-e", script]);',
      false,
    ],
    [
      "mutable alias",
      'import { spawnSync } from "node:child_process"; let launch; launch = spawnSync; launch("node", ["-e", script]);',
      false,
    ],
    [
      "argument escape",
      'import { spawnSync } from "node:child_process"; launch(spawnSync);',
      false,
    ],
    [
      "return escape",
      'import { spawnSync } from "node:child_process"; function launch() { return spawnSync; } launch()("node", ["-e", script]);',
      false,
    ],
    [
      "object escape",
      'import { spawnSync } from "node:child_process"; const api = { launch: spawnSync }; api.launch("node", ["-e", script]);',
      false,
    ],
    [
      "array escape",
      'import { spawnSync } from "node:child_process"; const api = [spawnSync]; api[0]("node", ["-e", script]);',
      false,
    ],
    [
      "bind escape",
      'import { spawnSync } from "node:child_process"; const launch = spawnSync.bind(null); launch("node", ["-e", script]);',
      false,
    ],
    [
      "apply escape",
      'import { spawnSync } from "node:child_process"; spawnSync.apply(null, ["node", ["-e", script]]);',
      false,
    ],
    [
      "namespace destructure",
      'import * as child from "node:child_process"; const { spawnSync: launch } = child; launch("node", ["-e", script]);',
      false,
    ],
    [
      "namespace alias",
      'import * as child from "node:child_process"; const api = child; api.spawnSync("node", ["-e", script]);',
      false,
    ],
    [
      "namespace method escape",
      'import * as child from "node:child_process"; const launch = child.spawnSync; launch("node", ["-e", script]);',
      false,
    ],
    [
      "computed literal",
      'import * as child from "node:child_process"; child["spawnSync"]("node", ["-e", script]);',
      false,
    ],
    [
      "computed variable",
      'import * as child from "node:child_process"; child[method]("node", ["-e", script]);',
      false,
    ],
    ["unsupported fork", 'import { fork } from "node:child_process"; fork("child.js");', false],
    [
      "CJS namespace",
      'const child = require("node:child_process"); child.spawnSync("node", ["-e", script]);',
      false,
    ],
    [
      "CJS destructure",
      'const { spawnSync } = require("child_process"); spawnSync("node", ["-e", script]);',
      false,
    ],
    ["CJS computed", 'require("node:child_process")["spawnSync"]("node", ["-e", script]);', false],
    ["CJS direct", 'require("node:child_process").spawnSync("node", ["-e", script]);', false],
    [
      "TS CJS import escape",
      'import child = require("node:child_process"); child.spawnSync("node", ["-e", script]);',
      false,
    ],
    [
      "dynamic import escape",
      'const child = await import("node:child_process"); child.spawnSync("node", ["-e", script]);',
      false,
    ],
    ["re-export escape", 'export { spawnSync } from "node:child_process";', false],
    [
      "Bun imported alias",
      'import { spawnSync } from "bun"; const launch = spawnSync; launch(["node", "-e", script]);',
      false,
    ],
    ["Bun method alias", 'const launch = Bun.spawnSync; launch(["node", "-e", script]);', false],
    ["Bun computed call", 'Bun["spawnSync"](["node", "-e", script]);', false],
    [
      "named import rename",
      'import { spawnSync as launch } from "node:child_process"; launch("node", ["-e", script]);',
      true,
    ],
    [
      "namespace direct",
      'import * as child from "node:child_process"; child.spawnSync("node", ["-e", script]);',
      true,
    ],
    [
      "default direct",
      'import child from "node:child_process"; child.spawnSync("node", ["-e", script]);',
      true,
    ],
    [
      "type-only import",
      'import type { ChildProcess } from "node:child_process"; function identity(value: ChildProcess) { return value; }',
      true,
    ],
    ["type-only export", 'export type { ChildProcess } from "node:child_process";', true],
    [
      "shadowed binding",
      'import { spawnSync } from "node:child_process"; function local(spawnSync) { const launch = spawnSync; return launch; }',
      true,
    ],
  ])("%s", (_name, code, supported) => {
    const source = `import "./helper"; const script = 'require("node:fs")'; ${code}`;
    const references = sourceCode(source);
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": source });
    if (supported) {
      expect(references).not.toContain("!unresolved-executable");
      expect(snapshot.graph.errors).toEqual([]);
    } else {
      expect(references).toContain("!unresolved-executable");
      expect(snapshot.graph.errors).toContain("unresolved/external code: !unresolved-executable");
    }
  });

  test("source changes between local and CI are read again", () => {
    const snapshot = fixture();
    const prior = snapshot.read;
    let reads = 0;
    const read = (name: string): string | undefined => {
      if (name !== "scripts/html/main.ts") return prior(name);
      reads += 1;
      return reads === 1 ? 'import "./helper";' : 'import "unregistered-later-dependency";';
    };
    const graph = executionGraph(snapshot.policy, read, {}, new Set());
    expect(reads).toBe(2);
    expect(graph.errors).toContain("unknown code dependency: unregistered-later-dependency");
  });
}
