import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { sourceCode } from "./harness-contract-graph";

export function contractImportEquals(): void {
  test.each([
    [
      "local external module",
      'import helper = require("./helper"); helper.run();',
      "./helper",
      undefined,
    ],
    [
      "missing external module",
      'import helper = require("./missing-helper"); helper.run();',
      "./missing-helper",
      "missing code: scripts/html/missing-helper.ts",
    ],
    [
      "unregistered package",
      'import helper = require("unregistered-package"); helper.run();',
      "unregistered-package",
      "unknown code dependency: unregistered-package",
    ],
    [
      "builtin module",
      'import fs = require("node:fs"); fs.statSync("input");',
      "node:fs",
      undefined,
    ],
    [
      "type-only builtin",
      'import type fs = require("node:fs"); type Stat = ReturnType<typeof fs.statSync>;',
      "node:fs",
      undefined,
    ],
    [
      "type-only missing module",
      'import type helper = require("./missing-helper"); type Value = typeof helper;',
      "./missing-helper",
      "missing code: scripts/html/missing-helper.ts",
    ],
  ] as const)("%s retains its literal dependency", (_name, source, dependency, error) => {
    expect(sourceCode(source)).toContain(dependency);
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": source });
    if (error) expect(snapshot.graph.errors).toContain(error);
    else expect(snapshot.graph.errors).toEqual([]);
    if (dependency === "./helper") {
      expect(snapshot.graph.local.has("scripts/html/helper.ts")).toBe(true);
      expect(snapshot.graph.ci.has("scripts/html/helper.ts")).toBe(true);
    }
  });

  test.each([
    ["global namespace alias", 'const api = Bun; api.spawnSync(["node", "-e", script]);', false],
    [
      "imported namespace alias",
      'import * as bun from "bun"; const api = bun; api.spawnSync(["node", "-e", script]);',
      false,
    ],
    [
      "default namespace alias",
      'import bun from "bun"; const api = bun; api.spawnSync(["node", "-e", script]);',
      false,
    ],
    ["global destructure", 'const { spawnSync } = Bun; spawnSync(["node", "-e", script]);', false],
    [
      "imported destructure",
      'import * as bun from "bun"; const { spawnSync } = bun; spawnSync(["node", "-e", script]);',
      false,
    ],
    ["namespace argument escape", "launch(Bun);", false],
    [
      "namespace return escape",
      'function api() { return Bun; } api().spawnSync(["node", "-e", script]);',
      false,
    ],
    [
      "namespace array escape",
      'const api = [Bun]; api[0].spawnSync(["node", "-e", script]);',
      false,
    ],
    [
      "globalThis Bun escape",
      'const api = globalThis.Bun; api.spawnSync(["node", "-e", script]);',
      false,
    ],
    [
      "globalThis computed Bun",
      'const api = globalThis["Bun"]; api.spawnSync(["node", "-e", script]);',
      false,
    ],
    ["globalThis unsupported direct", 'globalThis.Bun.spawnSync(["node", "-e", script]);', false],
    [
      "imported direct process",
      'import * as bun from "bun"; bun.spawnSync(["node", "-e", script]);',
      true,
    ],
    ["global environment member", "const environment = Bun.env;", true],
    ["imported ordinary member", 'import * as bun from "bun"; bun.YAML.parse("key: value");', true],
    [
      "global typeof guard",
      'if (typeof Bun !== "undefined") Bun.spawnSync(["node", "-e", script]);',
      true,
    ],
    ["globalThis typeof guard", 'if (typeof globalThis.Bun !== "undefined") {}', true],
    ["type-only qualified query", "type Spawn = ReturnType<typeof Bun.spawnSync>;", true],
    ["lexically shadowed Bun", "function local(Bun) { const api = Bun; return api; }", true],
  ] as const)("%s", (_name, code, supported) => {
    const source = `import "./helper"; const script = 'require("node:fs")'; ${code}`;
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": source });
    if (supported) {
      expect(sourceCode(source)).not.toContain("!unresolved-executable");
      expect(snapshot.graph.errors).toEqual([]);
    } else {
      expect(sourceCode(source)).toContain("!unresolved-executable");
      expect(snapshot.graph.errors).toContain("unresolved/external code: !unresolved-executable");
    }
  });
}
