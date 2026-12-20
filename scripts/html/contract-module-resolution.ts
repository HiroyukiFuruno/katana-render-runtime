import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fixture, replaceSources, withModulePackage } from "./contract-base-fixtures";
import { checkHarnessContract } from "./harness-contract";
import { resolveRepositoryCode } from "./harness-contract-cli";
import { executionGraph } from "./harness-contract-graph";

export function contractModuleResolution(): void {
  test("uses Bun package imports resolution and rejects unknown/unmanaged targets", () => {
    withModulePackage((root) => {
      expect(
        resolveRepositoryCode(root, ["scripts/"], "#owned/helper", "scripts/html/main.ts"),
      ).toBe("scripts/html/helper.ts");
      for (const reference of ["#unknown", "#unmanaged"])
        expect(() =>
          resolveRepositoryCode(root, ["scripts/"], reference, "scripts/html/main.ts"),
        ).toThrow();
    });
  });

  test("rejects an alias whose realpath escapes the repository", () => {
    withModulePackage((root) => {
      const outside = fs.mkdtempSync(path.join(os.tmpdir(), "external-module-resolution-"));
      try {
        fs.writeFileSync(path.join(outside, "helper.ts"), "export const external = true;");
        fs.renameSync(path.join(root, "scripts/html"), path.join(root, "scripts/original-html"));
        fs.symlinkSync(outside, path.join(root, "scripts/html"), "junction");
        expect(() =>
          resolveRepositoryCode(
            root,
            ["scripts/"],
            "#owned/helper",
            "scripts/original-html/main.ts",
          ),
        ).toThrow("external code resolution");
      } finally {
        fs.rmSync(outside, { recursive: true, force: true });
      }
    });
  });

  test("resolves package imports to ordinary managed source with its importer", () => {
    const snapshot = fixture();
    replaceSources(snapshot, { "scripts/html/main.ts": 'import "#owned/helper";' });
    const resolutions: Array<[string, string | undefined]> = [];
    snapshot.graph = executionGraph(
      snapshot.policy,
      snapshot.read,
      {},
      new Set(),
      snapshot.codeFiles,
      (name, importer) => {
        resolutions.push([name, importer]);
        return "scripts/html/helper.ts";
      },
    );
    expect(resolutions).toEqual([
      ["#owned/helper", "scripts/html/main.ts"],
      ["#owned/helper", "scripts/html/main.ts"],
    ]);
    expect(checkHarnessContract(snapshot)).toEqual([]);
    snapshot.tracked.delete("scripts/html/helper.ts");
    expect(checkHarnessContract(snapshot)).toContain("untracked code: scripts/html/helper.ts");
  });

  test.each([
    'import { spawnSync } from "node:child_process"; spawnSync("bun", [path.join(import.meta.dir, "child.ts")]);',
    'import { spawn as run } from "node:child_process"; run("node", [path.join(import.meta.dir, "child.ts")]);',
    'import * as child from "node:child_process"; child.spawn("bun", [path.join(import.meta.dir, "child.ts")]);',
    'import { spawnSync } from "node:child_process"; spawnSync(process.execPath, [path.join(import.meta.dir, "child.ts")]);',
    'import { spawn as run } from "bun"; run(["bun", path.join(import.meta.dir, "child.ts")]);',
  ])("follows fixed child source using the actual Node or Bun API signature: %s", (invocation) => {
    const snapshot = fixture();
    replaceSources(snapshot, {
      "scripts/html/main.ts": `import path from "node:path"; import "./helper"; ${invocation}`,
      "scripts/html/child.ts": 'import "./helper";',
    });
    snapshot.tracked.add("scripts/html/child.ts");
    expect(snapshot.graph.local.has("scripts/html/child.ts")).toBe(true);
    expect(snapshot.graph.ci.has("scripts/html/child.ts")).toBe(true);
    expect(checkHarnessContract(snapshot)).toEqual([]);
  });

  test.each([
    'import { spawn } from "node:child_process"; spawn(binary, args);',
    'import { spawnSync } from "node:child_process"; spawnSync("bun", args);',
    'import { spawnSync } from "node:child_process"; function run(process: unknown) { spawnSync(process.execPath, ["scripts/html/helper.ts"]); }',
  ])(
    "keeps unknown executable/interpreter and shadowed process identity closed: %s",
    (invocation) => {
      const snapshot = fixture();
      replaceSources(snapshot, { "scripts/html/main.ts": `import "./helper"; ${invocation}` });
      expect(checkHarnessContract(snapshot)).toContain(
        "unresolved/external code: !unresolved-executable",
      );
    },
  );
}
