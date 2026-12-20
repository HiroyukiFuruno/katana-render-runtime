import { expect, test } from "bun:test";
import { createHash } from "node:crypto";
import fs from "node:fs";
import { type NativeConsumerBinding, sourceCode } from "./harness-contract-graph";

export const nativeHtmlCallers = [
  ["scripts/html/dynamic-fidelity.ts", "src/lib.rs", "html-feature-lib-test"],
  ["scripts/html/toc-fidelity.ts", "src/lib.rs", "html-toc-lib-test"],
  ["scripts/html/fidelity-suite.ts", "examples/html_fidelity_probe.rs", "html-fidelity-example"],
] as const;

export function nativeHtmlSourceFixture(caller: string) {
  const member = "crates/katana-render-runtime";
  const paths = [
    "Cargo.toml",
    `${member}/Cargo.toml`,
    `${member}/src/lib.rs`,
    `${member}/examples/html_fidelity_probe.rs`,
    "scripts/release/html_diagnostic_sources.py",
    "docs/release/module-proofs.json",
    `${member}/examples/probe/frame.rs`,
  ];
  const files = new Map(paths.map((name) => [name, fs.readFileSync(name, "utf8")]));
  const source = fs.readFileSync(caller, "utf8");
  const records: NativeConsumerBinding[] = [];
  const inspect = (text = source, name = caller) =>
    sourceCode(text, {
      name,
      read: (path) => files.get(path),
      onNativeConsumerBinding: (record) => records.push(record),
    });
  return { files, source, records, inspect };
}

export const nativeConsumerMutations = [
  { name: "wrong caller", caller: "scripts/html/unknown.ts", needle: "", replacement: "" },
  { name: "shadow Bun", needle: "Bun.spawnSync(", replacement: "((Bun) => Bun.spawnSync)(" },
  { name: "wrong API", needle: "Bun.spawnSync(", replacement: "Bun.spawn(" },
  { name: "unknown additional call", needle: "", replacement: "\nBun.spawnSync([unbound]);" },
  {
    name: "duplicate native call",
    needle: "",
    replacement:
      "\nfunction extra(binary:string){Bun.spawnSync([binary, 'writes_fixture_feature_state_interactive', '--nocapture']);}",
  },
  {
    name: "wrong selector",
    needle: "writes_fixture_feature_state_interactive",
    replacement: "unverified_test",
  },
  { name: "wrong flags", needle: '"--nocapture"', replacement: '"--exact"' },
  {
    name: "head spread",
    needle: '[binary, "writes_fixture',
    replacement: '[...binary, "writes_fixture',
  },
];
export function contractNativeFixtures(): void {
  test.each(nativeHtmlCallers)(
    "native consumer %s registers only source ownership",
    (caller, entrypoint, argvClass) => {
      const actual = nativeHtmlSourceFixture(caller);
      const references = actual.inspect();
      expect(references).not.toContain("!unresolved-executable");
      expect(references).toContain(`crates/katana-render-runtime/${entrypoint}`);
      expect(actual.records).toHaveLength(1);
      expect(actual.records[0]).toMatchObject({
        caller,
        argvClass,
        proofKind: "source-ownership-classification",
        artifactVerified: false,
        executionVerified: false,
      });
      expect(actual.records[0]?.callerSourceSha256).toBe(
        createHash("sha256").update(actual.source).digest("hex"),
      );
      expect(actual.records[0]?.expectedProducerSources).toHaveLength(1);
      if (entrypoint === "src/lib.rs") {
        expect(actual.records[0]?.expectedProducerSources[0]?.path).toStartWith(
          "registry/katana-render-html-",
        );
      }
      expect(actual.files.has("binary")).toBe(false);
    },
  );
}
