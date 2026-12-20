import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { sourceCode } from "./harness-contract-graph";

export const interpolation = "$" + "{dependency}";
export function contractNodeEval(): void {
  test("inspects the real parser-generation child script and its builtin imports", () => {
    const source = fs.readFileSync(
      path.join(import.meta.dir, "../runtime-bundles/parser-body-onload-generation.test.ts"),
      "utf8",
    );
    const references = sourceCode(source);
    expect(references).toContain("!child-import:node:vm");
    expect(references).toContain("!child-import:node:fs");
    expect(references).not.toContain("!unresolved-executable");
  });

  test("routes an unknown static child import through the ordinary managed dependency check", () => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts":
        'import "./helper"; import { spawnSync } from "node:child_process"; const script = `require("unregistered-child")`; spawnSync("node", ["-e", script]);',
    });
    expect(checkHarnessContract(snapshot)).toContain("unknown code dependency: unregistered-child");
  });

  test.each([
    ["mutable let", 'let script = `require("node:vm")`;', "!unresolved-executable"],
    [
      "reassigned const",
      'const script = `require("node:vm")`; script = "changed";',
      "!unresolved-executable",
    ],
    [
      "interpolated template",
      `const dependency = "node:vm"; const script = \`require("${interpolation}")\`;`,
      "!unresolved-executable",
    ],
    ["unknown identifier", "const script = makeScript();", "!unresolved-executable"],
    [
      "shadowed identifier",
      'const script = `require("node:vm")`; function run(script: string) { spawnSync("node", ["-e", script]); }',
      "!unresolved-executable",
    ],
    [
      "duplicate declarator",
      "const script = 'require(\"node:vm\")', script = 'require(\"node:fs\")';",
      "!unresolved-executable",
    ],
    [
      "dynamic child require",
      "const script = `require(dependencyName)`;",
      "!child-import:!unresolved-import",
    ],
  ])("keeps non-static child source unresolved: %s", (_label, declaration, expected) => {
    const references = sourceCode(
      `import { spawnSync } from "node:child_process"; ${declaration} spawnSync("node", ["-e", script]);`,
    );
    expect(references).toContain(expected);
  });

  test("resolves a static StringLiteral payload as child source", () => {
    const references = sourceCode(
      'import { spawnSync } from "node:child_process"; const script = \'require("node:fs")\'; spawnSync("node", ["-e", script]);',
    );
    expect(references).toContain("!child-import:node:fs");
    expect(references).not.toContain("!unresolved-executable");
  });

  test.each([
    ["spread payload", 'spawnSync("node", ["-e", ...script]);', false],
    ["spread flag", 'spawnSync("node", [...["-e"], script]);', false],
    [
      "spread preload tail",
      'spawnSync("node", ["-e", script, ...["--require", "node:fs"]]);',
      false,
    ],
    ["unknown preload tail", 'spawnSync("node", ["-e", script, "--require", getModule()]);', false],
    ["known preload tail", 'spawnSync("node", ["-e", script, "--require", "node:fs"]);', false],
    ["outer argv spread", 'spawnSync("node", ...["-e", script]);', false],
    ["outer options spread", 'spawnSync("node", ["-e", script], ...options);', false],
    ["Bun tool spread", 'Bun.spawnSync([..."node", "-e", script]);', false],
    [
      "direct TDZ",
      'spawnSync("node", ["-e", script]); const script = `require("node:vm")`;',
      false,
    ],
    [
      "closure TDZ",
      'run(); const script = `require("node:vm")`; function run() { spawnSync("node", ["-e", script]); }',
      false,
    ],
    ["outer closure", 'function run() { spawnSync("node", ["-e", script]); } run();', false],
    ["arrow capture", '(() => spawnSync("node", ["-e", script]))();', false],
    [
      "default parameter capture",
      'run(); function run(value = spawnSync("node", ["-e", script])) {}',
      false,
    ],
    ["outer nested block", '{ spawnSync("node", ["-e", script]); }', false],
    [
      "cross switch cases",
      'switch (value) { case 0: const localScript = `require("node:vm")`; break; case 1: spawnSync("node", ["-e", localScript]); }',
      false,
    ],
    [
      "same callback block",
      'test("probe", () => { const localScript = `require("node:vm")`; spawnSync("node", ["-e", localScript]); });',
      true,
    ],
    [
      "same function block",
      'run(); function run() { const localScript = `require("node:vm")`; spawnSync("node", ["-e", localScript]); }',
      true,
    ],
    [
      "same nested block",
      'if (value) { const localScript = `require("node:vm")`; spawnSync("node", ["-e", localScript]); }',
      true,
    ],
    [
      "same switch case",
      'switch (value) { case 0: const localScript = `require("node:vm")`; spawnSync("node", ["-e", localScript]); break; }',
      true,
    ],
    [
      "ordered declarators",
      'const localScript = `require("node:vm")`, result = spawnSync("node", ["-e", localScript]);',
      true,
    ],
  ])(
    "requires exact eval argv and an initialized same execution block: %s",
    (label, code, accepted) => {
      const declaration =
        label === "direct TDZ" || label === "closure TDZ"
          ? ""
          : 'const script = `require("node:vm")`;';
      const source = `import "./helper"; import { spawnSync } from "node:child_process"; ${declaration} ${code}`;
      const references = sourceCode(source);
      const snapshot = fixture();
      replaceSources(snapshot, { "scripts/html/main.ts": source });
      if (accepted) {
        expect(references).toContain("!child-import:node:vm");
        expect(references).not.toContain("!unresolved-executable");
        expect(snapshot.graph.errors).toEqual([]);
      } else {
        expect(references).toContain("!unresolved-executable");
        expect(snapshot.graph.errors).toContain("unresolved/external code: !unresolved-executable");
      }
    },
  );
}
