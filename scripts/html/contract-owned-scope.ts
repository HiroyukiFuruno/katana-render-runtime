import { expect, test } from "bun:test";
import { fixture, replaceSources } from "./contract-base-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { sourceCode } from "./harness-contract-graph";

export function contractOwnedScope(): void {
  test("rejects missing local bridge and missing CI registration", () => {
    const snapshot = fixture();
    replaceSources(snapshot, { [snapshot.policy.ciWorkflow]: "run: just unknown" });
    expect(checkHarnessContract(snapshot)).toContain(
      "CI registration missing: scripts/html/main.ts",
    );
  });

  test("directory test registration derives files, not a fixed passing file allowlist", () => {
    const snapshot = fixture();
    snapshot.codeFiles.push("scripts/html/extra_test.ts");
    snapshot.tracked.add("scripts/html/extra_test.ts");
    snapshot.policy.localRecipes = ["directory-tests"];
    replaceSources(snapshot, {
      Justfile: `${snapshot.read("Justfile")}directory-tests arg=default:\n    bun test scripts/html\n`,
      [snapshot.policy.ciWorkflow]: 'run: just VERSION="1" directory-tests',
      "scripts/html/extra_test.ts": 'import "./main"',
      [snapshot.policy.localBridge.source]: 'Lane("assets", "directory-tests")',
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test("an executable JSON-named child is code, unlike a JSON data import", () => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts": 'Bun.spawnSync(["python3", "tmp/runner.json"]);',
    });
    expect(checkHarnessContract(snapshot)).toContain("misplaced code: tmp/runner.json");
  });

  test("tracks a literal Just command wrapper through its Python script", () => {
    const source =
      'Bun.spawnSync(["just", "--command", "python3", "scripts/release/native_coverage_result_cli.py", "--repo", root, "local-validate", "--producer", "root"]);';
    const references = sourceCode(source);
    expect(references).toContain("!execute:scripts/release/native_coverage_result_cli.py");
    expect(references).not.toContain("!unresolved-executable");
  });

  test.each([
    ["missing script", 'Bun.spawnSync(["just", "--command", "python3"]);'],
    [
      "dynamic script path",
      'Bun.spawnSync(["just", "--command", "python3", path.join(root, script)]);',
    ],
    ["unsupported interpreter", 'Bun.spawnSync(["just", "--command", "ruby", "runner.py"]);'],
    ["spread payload", 'Bun.spawnSync(["just", "--command", ...command]);'],
  ])("rejects an unresolved Just child command: %s", (_name, source) => {
    expect(sourceCode(source)).toContain("!unresolved-executable");
  });

  test("rejects unmanaged declarations without reading their private contents", () => {
    const snapshot = fixture();
    snapshot.declaredCode = ["tmp/private-core.ts"];
    const prior = snapshot.read;
    snapshot.read = (name) => {
      if (name.startsWith("tmp/")) throw new Error("private content must not be read");
      return prior(name);
    };
    expect(checkHarnessContract(snapshot)).toContain("misplaced code: tmp/private-core.ts");
  });

  test.each(['import path from "node:path";', 'import * as path from "node:path";'])(
    "resolves fixed node:path join child with importer ownership: %s",
    (binding) => {
      const snapshot = fixture();
      replaceSources(snapshot, {
        "scripts/html/main.ts": `${binding} import "./helper"; Bun.spawnSync(["bun", path.join(import.meta.dir, "child.ts"), ...args]);`,
        "scripts/html/child.ts": 'import "./helper";',
      });
      snapshot.tracked.add("scripts/html/child.ts");
      expect(snapshot.graph.local.has("scripts/html/child.ts")).toBe(true);
      expect(snapshot.graph.ci.has("scripts/html/child.ts")).toBe(true);
      expect(checkHarnessContract(snapshot)).toEqual([]);
    },
  );

  test.each([
    'Bun.spawnSync(["bun", child]);',
    'Bun.spawnSync(["bun", "run", child]);',
    'Bun.spawnSync(["node", "-e", child]);',
    'import { execFile } from "node:child_process"; execFile("bun", [child]);',
    'import { execSync } from "node:child_process"; execSync(child);',
    'const path = fake; Bun.spawnSync(["bun", path.join(import.meta.dir, "helper.ts")]);',
    'import path from "node:path"; function run(path: unknown) { Bun.spawnSync(["bun", path.join(import.meta.dir, "helper.ts")]); }',
  ])("fails closed for unresolved code-child or false/shadowed path binding: %s", (source) => {
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": `import "./helper"; ${source}` });
    expect(checkHarnessContract(snapshot)).toContain(
      "unresolved/external code: !unresolved-executable",
    );
  });

  test("ignores dynamic magick data arguments while rejecting importer-relative TMP/JSON/external executable locators", () => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts":
        'import "./helper"; Bun.spawnSync(["magick", "compare", input, output]);',
    });
    expect(checkHarnessContract(snapshot)).toEqual([]);
    replaceSources(snapshot, {
      "scripts/html/main.ts":
        'import path from "node:path"; import "./helper"; Bun.spawnSync(["bun", path.join(import.meta.dir, "../../tmp/child.json")]);',
    });
    expect(checkHarnessContract(snapshot)).toContain("misplaced code: tmp/child.json");
    replaceSources(snapshot, {
      "scripts/html/main.ts":
        'import path from "node:path"; import "./helper"; Bun.spawnSync(["bun", path.join(import.meta.dir, "../../../external/child.ts")]);',
    });
    expect(checkHarnessContract(snapshot)).toContain(
      "unresolved/external code: ../../../external/child.ts",
    );
  });
}
