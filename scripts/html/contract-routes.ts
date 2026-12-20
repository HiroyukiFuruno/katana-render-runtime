import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { hostEvidenceSourceVerified, sourceCode } from "./harness-contract-graph";

export function contractRoutes(): void {
  test.each([
    [
      "runtime",
      "runtime-rust-facts-host.ts",
      '["mathjax", "native-width", "classic", "macho-noso"].includes(modeOrReceipt ?? "")',
      '["mathjax", "native-width", "classic"].includes(modeOrReceipt ?? "")',
    ],
    [
      "protocol",
      "runtime-rust-facts-host-protocol.ts",
      '    "macho-noso": ["--macho-noso"],\n',
      "",
    ],
  ])(
    "Rust facts host %s source pin rejects compact-query drift",
    (_label, basename, before, after) => {
      const name = `scripts/runtime-bundles/${basename}`;
      const source = fs.readFileSync(
        path.resolve(import.meta.dir, `../runtime-bundles/${basename}`),
        "utf8",
      );
      expect(hostEvidenceSourceVerified(name, source)).toBe(true);
      const drifted = source.replace(before, after);
      expect(drifted).not.toBe(source);
      expect(hostEvidenceSourceVerified(name, drifted)).toBe(false);
    },
  );

  test.each([
    [
      "Cargo package identity",
      "runtime-rust-facts-host-metadata.ts",
      'metadata.target_directory !== path.join(root, "target")',
      "false",
    ],
    [
      "MathJax fixture root",
      "pre-split-mathjax-facts.ts",
      "runRustFactsHost(root, mode, fixture, receipt)",
      "runRustFactsHost(root, mode, root, receipt)",
    ],
    [
      "MathJax source authority",
      "runtime-rust-facts-host-inputs.ts",
      '"scripts/runtime-bundles/pre-split-mathjax-facts.ts"',
      '"scripts/runtime-bundles/unregistered.ts"',
    ],
    [
      "fixed Just evaluation",
      "runtime-rust-facts-host-inputs.ts",
      '["--evaluate", "NATIVE_JUST_EXECUTABLE"]',
      '["--evaluate", "OTHER_EXECUTABLE"]',
    ],
    [
      "Just invocation origin",
      "runtime-rust-facts-host-inputs.ts",
      'toolLocation(root, "just", environment)',
      "environment.UNTRUSTED_JUST",
    ],
    [
      "Just invocation path validation",
      "runtime-rust-facts-host-inputs.ts",
      "!path.isAbsolute(invocationPath)",
      "false",
    ],
    ["Just evaluation timeout", "runtime-rust-facts-host-inputs.ts", "    timeout: 120_000,\n", ""],
    [
      "Just metadata invocation",
      "runtime-rust-facts-host.ts",
      '    just.invocationPath,\n    "rust-facts-host-metadata",',
      '    process.env.UNTRUSTED_JUST ?? just.invocationPath,\n    "rust-facts-host-metadata",',
    ],
    [
      "Just build invocation",
      "runtime-rust-facts-host.ts",
      '    before.tools.just.invocationPath ?? before.tools.just.executable.path,\n    "rust-facts-host-build",',
      '    process.env.UNTRUSTED_JUST ?? before.tools.just.executable.path,\n    "rust-facts-host-build",',
    ],
    [
      "Just canonical target validation",
      "runtime-rust-facts-host-protocol.ts",
      'canonicalRegularFile(fs.realpathSync(just), "Rust facts host Just")',
      'canonicalRegularFile(just, "Rust facts host Just")',
    ],
  ])("Rust facts host source pin rejects %s drift", (_label, basename, before, after) => {
    const name = `scripts/runtime-bundles/${basename}`;
    const source = fs.readFileSync(
      path.resolve(import.meta.dir, `../runtime-bundles/${basename}`),
      "utf8",
    );
    const changed = source.replace(before, after);
    expect(changed).not.toBe(source);
    expect(hostEvidenceSourceVerified(name, source)).toBe(true);
    expect(sourceCode(source, { name, read: () => undefined })).not.toContain(
      "!unresolved-executable",
    );
    expect(hostEvidenceSourceVerified(name, changed)).toBe(false);
    expect(sourceCode(changed, { name, read: () => undefined })).toContain(
      "!unresolved-executable",
    );
  });
}
