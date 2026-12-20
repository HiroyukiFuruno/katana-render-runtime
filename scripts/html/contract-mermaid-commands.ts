import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { version as swcVersion } from "@swc/core";
import { nativeUnitCaller, nativeUnitWrapper } from "./contract-stream-fixtures";
import { sourceCode, type UnitExecutableBinding } from "./harness-contract-graph";

export const nativeCliProducer = "scripts/mermaid/native-render-provenance.ts";

export const compressorCaller = "scripts/runtime-assets/runtime-package-asset-compressor_test.ts";

export const compressorScript = "scripts/runtime-assets/runtime-package-asset-compressor.ts";
export function contractMermaidCommands(): void {
  test.each([
    ["canonical", "caller", null, null, true],
    ["different binary", "caller", "process.execPath", "otherBinary", false],
    ["different child program", "caller", "process.stdout.write", "process.stderr.write", false],
    ["different wrapper launch", "wrapper", "spawn(binary", "spawn(otherBinary", false],
  ] as const)(
    "native batch reviewed fixture boundary: %s",
    (_label, role, before, after, accepted) => {
      const caller = "scripts/mermaid/native-render-batch_test.ts";
      const wrapper = "scripts/mermaid/native-cli-process.ts";
      const sources = {
        caller: fs.readFileSync(
          path.join(import.meta.dir, "../mermaid/native-render-batch_test.ts"),
          "utf8",
        ),
        wrapper: fs.readFileSync(
          path.join(import.meta.dir, "../mermaid/native-cli-process.ts"),
          "utf8",
        ),
      };
      if (before !== null && after !== null) sources[role] = sources[role].replace(before, after);
      const references = sourceCode(sources.wrapper, {
        name: wrapper,
        importer: caller,
        importerSource: sources.caller,
        read: (name) =>
          name === caller ? sources.caller : name === wrapper ? sources.wrapper : undefined,
      });
      expect(references.includes("!unresolved-executable")).toBe(!accepted);
    },
  );

  test("classifies the actual native helper only with a matching production or pinned unit context", () => {
    const wrapper = fs.readFileSync(
      path.join(import.meta.dir, "../mermaid/native-cli-process.ts"),
      "utf8",
    );
    const producer = fs.readFileSync(
      path.join(import.meta.dir, "../mermaid/native-render-provenance.ts"),
      "utf8",
    );
    const unit = fs.readFileSync(
      path.join(import.meta.dir, "../mermaid/native-cli-process_test.ts"),
      "utf8",
    );
    const read = (name: string) =>
      name === nativeCliProducer ? producer : name === nativeUnitCaller ? unit : undefined;
    const production = sourceCode(wrapper, {
      name: nativeUnitWrapper,
      importer: nativeCliProducer,
      read,
    });
    const unitContext = sourceCode(wrapper, {
      name: nativeUnitWrapper,
      importer: nativeUnitCaller,
      importerSource: unit,
      read,
    });
    const missingCallerBytes = sourceCode(wrapper, {
      name: nativeUnitWrapper,
      importer: nativeUnitCaller,
      read,
    });
    expect(producer).toContain('import { spawnNativeCli } from "./native-cli-process"');
    expect(production).not.toContain("!unresolved-executable");
    expect(unitContext).not.toContain("!unresolved-executable");
    expect(missingCallerBytes).toContain("!unresolved-executable");
    expect(sourceCode(wrapper, { name: nativeUnitWrapper, read })).toContain(
      "!unresolved-executable",
    );
  });

  test("binds only the canonical compressor CLI and its three finite argument vectors", () => {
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
      read: (name) => (name === compressorScript ? script : undefined),
      onUnitBinding: (binding) => bindings.push(binding),
    });
    expect(references).not.toContain("!unresolved-executable");
    expect(bindings).toHaveLength(1);
    expect(bindings[0]).toMatchObject({
      proofKind: "reviewed-canonical-unit-source",
      artifactVerified: false,
      caller: compressorCaller,
      wrapper: compressorScript,
      swcVersion,
      executions: [
        {
          kind: "unit-runtime-asset-compressor-cli",
          executable: "process.execPath",
          script: compressorScript,
          argv: [
            ["--write", "--zenuml-only"],
            ["--zenuml-only", "--check"],
            ["--check", "--zenuml-only"],
          ],
          cwd: "temporaryRoot()",
          stdio: { stdout: "pipe", stderr: "pipe" },
        },
      ],
    });
  });
}
