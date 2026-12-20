import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { repositorySnapshot } from "./harness-contract-cli";
import { sourceCode } from "./harness-contract-graph";

export const root = path.resolve(import.meta.dir, "../..");

export const gate = "scripts/runtime-bundles/unused-raw-report.ts";

export const adapterTest = "scripts/runtime-bundles/runtime-unused-semantic-adapter_test_actual.ts";
export const realmTest =
  "scripts/runtime-bundles/runtime-unused-semantic-adapter_test_realm-cases.ts";

export const read = (name: string) => fs.readFileSync(path.join(root, name), "utf8");

export const references = (
  name: string,
  source = read(name),
  changedRead: (name: string) => string | undefined = read,
) => sourceCode(source, { name, read: changedRead });
export function contractScratchImports(): void {
  test("binds the reviewed drawio candidate rasterizer to its CLI producers", () => {
    const name = "scripts/drawio/candidate-svg-rasterize.ts";
    const source = read(name);
    const actual = references(name, source);
    expect(actual).toContain("crates/katana-render-runtime-cli/src/main.rs");
    expect(actual).not.toContain("!unresolved-executable");
    const changed = source.replace('"drawio", "rasterize"', '"drawio", "render"');
    expect(changed).not.toBe(source);
    expect(references(name, changed)).toContain("!unresolved-executable");
    expect(
      references(name, source, (name) =>
        name.endsWith("diagram_cmd.rs") ? undefined : read(name),
      ),
    ).toContain("!unresolved-executable");
    expect(
      references(name, source, (name) =>
        name.endsWith("diagram_cmd.rs") ? `${read(name)}\n// modified producer` : read(name),
      ),
    ).toContain("!unresolved-executable");
    expect(
      references(name, source, (name) =>
        name === "crates/katana-render-runtime-cli/src/main.rs"
          ? read(name).replace("mod diagram_cmd;", "")
          : read(name),
      ),
    ).toContain("!unresolved-executable");
  });

  test("recognizes the current native source inventory calls and stays fail-closed for dynamic argv", () => {
    const name = "scripts/mermaid/native-build-receipt.ts";
    const source = read(name);
    expect(references(name, source)).not.toContain("!unresolved-executable");
    const changed = source.replace('["ls-files", "-z"]', '["ls-files", dynamicArg]');
    expect(changed).not.toBe(source);
    expect(references(name, changed)).toContain("!unresolved-executable");
  });

  test("binds current full raw Biome and library queries without suppressing unknown routes", () => {
    for (const name of [
      gate,
      "scripts/runtime-bundles/unused-tool-pins.ts",
      "scripts/runtime-bundles/unused-query.ts",
      "scripts/runtime-bundles/runtime-unused-check.ts",
      "scripts/runtime-bundles/runtime-unused-semantic-adapter.ts",
      adapterTest,
      realmTest,
      "scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts",
    ]) {
      const actual = references(name);
      expect(actual).not.toContain("!unresolved-executable");
      expect(actual).not.toContain("!unresolved-import");
    }
    expect(references(adapterTest)).toContain(
      "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mermaid/runtime_definition.ts",
    );
    expect(references("scripts/runtime-bundles/unused-query.ts")).toContain(
      "!execute-local:runtime-unused-semantic-node.ts",
    );
  });

  test("binds the scratch import after an offset shift and rejects a different fixture source", () => {
    const source = read(adapterTest);
    const shifted = `\n${source}`;
    expect(references(adapterTest, shifted)).not.toContain("!unresolved-import");
    const changed = shifted.replace("...raw.keys()", "...raw.values()");
    expect(changed).not.toBe(shifted);
    expect(references(adapterTest, changed)).toContain("!unresolved-import");
  });

  test("accepts the reviewed MathJax preflight sources and rejects changed routes", () => {
    const cli = "scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts";
    const inputs = "scripts/runtime-bundles/runtime-mathjax-audit-evidence-inputs.ts";
    for (const name of [cli, inputs]) {
      expect(references(name)).not.toContain("!unresolved-executable");
    }
    const changedCli = read(cli).replace(
      'process.argv[2] === "preflight"',
      'process.argv[2] === "preflight-alt"',
    );
    expect(changedCli).not.toBe(read(cli));
    expect(references(cli, changedCli)).toContain("!unresolved-executable");
    const changedInputs = read(inputs).replace("process.env.BIOME_BINARY ||", "false ||");
    expect(changedInputs).not.toBe(read(inputs));
    expect(references(inputs, changedInputs)).toContain("!unresolved-executable");
  });

  test("binds only the hermetic duplication CLI that copies and hashes current sources", () => {
    const testPath = "scripts/quality/duplication-check_test.ts";
    const actual = references(testPath);
    expect(actual).toContain("!execute-local:duplication-check.ts");
    expect(actual).not.toContain("!unresolved-executable");
    const snapshot = repositorySnapshot(root, []);
    expect(
      snapshot.graph.errors.filter((error) => error.includes("!unresolved-executable")),
    ).toEqual([]);
  });

  test("keeps duplication CLI origin unresolved without its current source closure", () => {
    const testPath = "scripts/quality/duplication-check_test.ts";
    expect(references(testPath, read(testPath), () => undefined)).toContain(
      "!unresolved-executable",
    );
  });

  test.each(["resource-common.ts", "resource-image-validation.ts"])(
    "rejects duplication CLI fixture without Draw.io dependency %s",
    (dependency) => {
      const testPath = "scripts/quality/duplication-check_test.ts";
      const missing = `scripts/drawio/${dependency}`;
      expect(
        references(testPath, read(testPath), (name) => (name === missing ? undefined : read(name))),
      ).toContain("!unresolved-executable");
    },
  );

  test.each([
    ["additional caller invocation", "", "\nrunDuplicationCli('/untrusted', ['--help']);\n"],
    ["global runtime alias", "", "\nconst childRuntime = Bun;\n"],
    ["copy source", '"owned-source-inventory.ts"', '"unreviewed-source.ts"'],
    ["copy destination", '"scripts/quality"', '"scripts/unreviewed"'],
    ["import alias", "  copyFileSync,", "  copyFileSync as copySource,"],
    [
      "source hash assertion",
      "sha256(readFileSync(path.join(import.meta.dir, source))),",
      "sha256(readFileSync(path.join(import.meta.dir, source))).toUpperCase(),",
    ],
    [
      "spawn substitution",
      "Bun.spawnSync([process.execPath, script, ...args], { cwd: repo });",
      'Bun.spawnSync(["bun", script, ...args], { cwd: repo });',
    ],
    [
      "additional command",
      "return Bun.spawnSync([process.execPath, script, ...args], { cwd: repo });",
      'Bun.spawnSync(["bun", "scripts/child.ts"]); return Bun.spawnSync([process.execPath, script, ...args], { cwd: repo });',
    ],
    [
      "shadowed runtime",
      "function runDuplicationCli(repo: string, args: string[]):",
      "function runDuplicationCli(repo: string, args: string[], Bun: unknown):",
    ],
  ])("rejects duplication CLI origin after %s mutation", (_label, before, after) => {
    const testPath = "scripts/quality/duplication-check_test.ts";
    const source = read(testPath);
    if (before) expect(source).toContain(before);
    const changed = before ? source.replace(before, after) : source + after;
    const importedAlias =
      _label === "import alias" ? changed.replaceAll("copyFileSync(", "copySource(") : changed;
    expect(importedAlias).not.toBe(source);
    expect(references(testPath, importedAlias)).toContain("!unresolved-executable");
  });
}
