import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { defaultRustFactsHostReceipt, type RustFactsHostReceipt } from "./runtime-rust-facts-host";
import { currentRustFactsHostInputs, hostFileRecord } from "./runtime-rust-facts-host-inputs";
import {
  createRustFactsHostAttemptDirectory,
  hostBuildOutputRecord,
  publishRustFactsHostBinary,
} from "./runtime-rust-facts-host-protocol";
import { hostFixtureInputs } from "./runtime-rust-facts-host-test-fixture";

export const directory = fs.realpathSync(
  fs.mkdtempSync(path.join(os.tmpdir(), "rust-facts-host-unit-")),
);
export function cleanupHostFixtures(): void {
  fs.rmSync(directory, { recursive: true, force: true });
}
const authorities = [
  "scripts/runtime-bundles/mathjax-source-files.ts",
  "scripts/runtime-bundles/mathjax-owned-diagnostics.ts",
  "scripts/runtime-bundles/pre-split-mathjax-facts.ts",
  "scripts/runtime-bundles/pre-split-facts.ts",
  "scripts/runtime-bundles/pre-split-rust.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-metadata.ts",
  "crates/kdr-linter/tests/support/pre_split_fixture.rs",
  "Cargo.toml",
  "Cargo.lock",
  "Justfile",
  "moon.yml",
  "package.json",
  "bun.lock",
  "scripts/runtime-bundles/runtime-rust-facts-host.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts",
  "scripts/runtime-bundles/runtime-rust-facts-host-protocol.ts",
  "scripts/runtime-bundles/runtime-unused-mathjax.ts",
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts",
  "scripts/runtime-bundles/runtime-unused-rust-classic.ts",
  "scripts/html/harness-contract-graph.ts",
  "scripts/html/harness-contract-policy.json",
  "scripts/quality/owned-validation-contract.ts",
  "scripts/build/cargo_capacity_guard.py",
  "scripts/release/toml_loader.py",
  "crates/kdr-linter/Cargo.toml",
  "crates/kdr-linter/src/bin/mathjax_consumer_facts.rs",
  "dependency/Cargo.toml",
  "dependency/src/lib.rs",
];

export function write(root: string, name: string, text: string): string {
  const file = path.join(root, name);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  return file;
}

export function fixture(nested = false) {
  fs.mkdirSync(directory, { recursive: true });
  const parent = fs.mkdtempSync(path.join(directory, "source-"));
  const root = nested ? path.join(parent, "child/repository") : parent;
  fs.mkdirSync(root, { recursive: true });
  for (const name of authorities) write(root, name, `fixture source: ${name}`);
  write(
    root,
    "Justfile",
    [
      "NATIVE_JUST_EXECUTABLE := just_executable()",
      "REPO_ROOT := justfile_directory()",
      'CARGO := "cargo"',
      'CARGO_BUILD := "cargo"',
      "rust-facts-host-build root=REPO_ROOT:",
      '    @CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO_BUILD}} build --locked -p kdr-linter --bin mathjax_consumer_facts',
      "rust-facts-host-metadata root=REPO_ROOT:",
      '    @CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO}} metadata --locked --format-version 1',
    ].join("\n"),
  );
  const { metadata, tools } = hostFixtureInputs(root);
  const inputs = currentRustFactsHostInputs(root, metadata, tools);
  const proofDirectory = "tmp/quality/rust-facts-host/current/unit-proof";
  const processProof = (label: string) => {
    const value = {
      argv: [tools.just.executable.path, label, root],
      cwd: root,
      exitCode: 0,
      signal: null,
      error: null,
      stdout: hostFileRecord(
        write(root, `${proofDirectory}/${label}.stdout`, JSON.stringify(metadata)),
      ),
      stderr: hostFileRecord(write(root, `${proofDirectory}/${label}.stderr`, "")),
    };
    write(root, `${proofDirectory}/${label}.process.json`, JSON.stringify(value));
    return value;
  };
  const buildOutput = hostBuildOutputRecord(
    write(
      root,
      `target/debug/mathjax_consumer_facts${process.platform === "win32" ? ".exe" : ""}`,
      "unit fixture; never executed",
    ),
  );
  const receipt = defaultRustFactsHostReceipt(root);
  const attempt = "00000000-0000-4000-8000-000000000001";
  createRustFactsHostAttemptDirectory(root, receipt, attempt);
  const binary = publishRustFactsHostBinary(root, receipt, attempt, buildOutput);
  const value: RustFactsHostReceipt = {
    schema: "krr-rust-facts-host/v2",
    status: "prepared",
    root,
    attempt: "00000000-0000-4000-8000-000000000001",
    inputs,
    buildOutput,
    binary,
    metadataBefore: processProof("rust-facts-host-metadata"),
    build: processProof("rust-facts-host-build"),
    metadataAfter: processProof("rust-facts-host-metadata"),
  };
  fs.writeFileSync(receipt, JSON.stringify(value));
  return { root, receipt, value, metadata };
}

export function publishFixtureExecutable(f: ReturnType<typeof fixture>, executable: string) {
  const target = f.value.buildOutput.path;
  fs.writeFileSync(target, executable);
  fs.chmodSync(target, 0o755);
  const buildOutput = hostBuildOutputRecord(target);
  const binary = publishRustFactsHostBinary(f.root, f.receipt, f.value.attempt, buildOutput);
  f.value.buildOutput = buildOutput;
  f.value.binary = binary;
  fs.writeFileSync(f.receipt, JSON.stringify(f.value));
  return { target, binary };
}
