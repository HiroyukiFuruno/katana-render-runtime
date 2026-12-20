import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { sourceCode } from "./harness-contract-graph";

export function contractStandardEntry(): void {
  test.each([
    [
      "path TDZ",
      'Bun.spawnSync([process.execPath, script, ...args]); const script = path.join(import.meta.dir, "child.ts");',
    ],
    [
      "cross closure",
      'const script = path.join(import.meta.dir, "child.ts"); function run() { Bun.spawnSync([process.execPath, script, ...args]); }',
    ],
    [
      "mutable path",
      'let script = path.join(import.meta.dir, "child.ts"); Bun.spawnSync([process.execPath, script, ...args]);',
    ],
    [
      "reassigned path",
      'const script = path.join(import.meta.dir, "child.ts"); script = getPath(); Bun.spawnSync([process.execPath, script, ...args]);',
    ],
    [
      "reassigned provider",
      'path = getPath(); const script = path.join(import.meta.dir, "child.ts"); Bun.spawnSync([process.execPath, script, ...args]);',
    ],
    [
      "shadowed path",
      'function run(path: unknown) { const script = path.join(import.meta.dir, "child.ts"); Bun.spawnSync([process.execPath, script, ...args]); }',
    ],
    [
      "shadowed runtime",
      'function run(process: unknown) { const script = path.join(import.meta.dir, "child.ts"); Bun.spawnSync([process.execPath, script, ...args]); }',
    ],
    [
      "computed runtime",
      'const script = path.join(import.meta.dir, "child.ts"); Bun.spawnSync([process["execPath"], script, ...args]);',
    ],
    ["unknown child", 'Bun.spawnSync(["bun", child, ...args]);'],
    ["prefix spread", 'Bun.spawnSync(["bun", ...prefix, "scripts/child.ts", ...args]);'],
    ["package route spread", 'Bun.spawnSync(["bun", "run", "package-task", ...args]);'],
    ["eval tail", 'Bun.spawnSync(["node", "-e", "void 0", ...args]);'],
  ])("managed source selection rejects %s", (_name, body) => {
    expect(sourceCode(`import path from "node:path"; ${body}`)).toContain("!unresolved-executable");
  });

  test.each([
    ["scripts/quality/owned-source-inventory.ts", undefined],
    ["scripts/runtime-assets/depends-update-all.ts", "!execute:scripts/runtime-assets/update.ts"],
    ["scripts/runtime-assets/drawio-war-extractor.ts", undefined],
    ["scripts/runtime-assets/latest-check.ts", undefined],
    ["scripts/runtime-assets/update_test.ts", undefined],
    ["scripts/runtime-assets/update-drawio_test.ts", undefined],
    ["scripts/runtime-assets/published-asset.ts", "!execute:scripts/release/module_packages.py"],
  ])("actual bounded data or managed-source caller remains classified: %s", (name, child) => {
    const source = fs.readFileSync(path.join(import.meta.dir, "../..", name), "utf8");
    const references = sourceCode(source, { name, read: () => undefined });
    expect(references).not.toContain("!unresolved-executable");
    if (child) expect(references).toContain(child);
  });
}
