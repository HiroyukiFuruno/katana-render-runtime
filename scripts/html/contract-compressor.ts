import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { compressorCaller, compressorScript } from "./contract-mermaid-commands";
import { sourceCode, type UnitExecutableBinding } from "./harness-contract-graph";

export function contractCompressor(): void {
  test.each([
    ["executable", "process.execPath", "process.env.KRR_TEST_RUNTIME"],
    ["canonical script", "./runtime-package-asset-compressor.ts", "./other.ts"],
    ["temporary cwd", "cwd: root", "cwd: process.cwd()"],
    ["stdio capture", 'stdout: "pipe"', 'stdout: "inherit"'],
    ["argument vector", '["--write", "--zenuml-only"]', '["--write", "--check"]'],
    [
      "additional spawn",
      "const cli = Bun.spawn(",
      'Bun.spawn(["node"], {}); const cli = Bun.spawn(',
    ],
  ])("rejects compressor unit route changes to %s", (_name, before, after) => {
    const actual = fs.readFileSync(
      path.join(import.meta.dir, "../runtime-assets/runtime-package-asset-compressor_test.ts"),
      "utf8",
    );
    expect(actual).toContain(before);
    const changed = actual.replace(before, after);
    const bindings: UnitExecutableBinding[] = [];
    const references = sourceCode(changed, {
      name: compressorCaller,
      read: (name) =>
        name === compressorScript
          ? fs.readFileSync(
              path.join(import.meta.dir, "../runtime-assets/runtime-package-asset-compressor.ts"),
              "utf8",
            )
          : undefined,
      onUnitBinding: (binding) => bindings.push(binding),
    });
    expect(references).toContain("!unresolved-executable");
    expect(bindings).toEqual([]);
  });

  test.each(["unknown caller", "missing script source", "changed script source"])(
    "%s cannot borrow the canonical compressor binding",
    (condition) => {
      const caller = fs.readFileSync(
        path.join(import.meta.dir, "../runtime-assets/runtime-package-asset-compressor_test.ts"),
        "utf8",
      );
      const script = fs.readFileSync(
        path.join(import.meta.dir, "../runtime-assets/runtime-package-asset-compressor.ts"),
        "utf8",
      );
      const bindings: UnitExecutableBinding[] = [];
      const references = sourceCode(caller, {
        name: compressorCaller,
        ...(condition === "unknown caller"
          ? { importer: "scripts/runtime-assets/other_test.ts" }
          : {}),
        read: (name) =>
          condition === "missing script source"
            ? undefined
            : name === compressorScript
              ? condition === "changed script source"
                ? `${script}\n// changed source`
                : script
              : undefined,
        onUnitBinding: (binding) => bindings.push(binding),
      });
      expect(references).toContain("!unresolved-executable");
      expect(bindings).toEqual([]);
    },
  );
}
